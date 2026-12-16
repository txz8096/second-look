#!/usr/bin/env python3
"""Recurring Second Look reviews.

Three ways a review can recur, set up after the first report:

  app       A scheduled task in the Claude desktop app or the Codex app runs the review.
            This script only records the cadence, so `status` knows when the next one is due.
  headless  A daily local job (launchd on macOS, cron on Linux) runs `check`. When a review is
            due, it installs any newer Second Look from main, then starts Claude Code or Codex
            without a window to run the review, then opens
            the report in their browser and shows a notification that it's ready.
  notify    The same daily job only shows a notification that a review is due.

Usage: python3 schedule.py set --days 14 --method app --app "Claude desktop"
       python3 schedule.py set --days 14 --method headless --agent claude
       python3 schedule.py set --days 14 --method notify
       python3 schedule.py off               stop recurring reviews
       python3 schedule.py status            print the current setting as JSON
       python3 schedule.py reviewed          record that a review just ran
       python3 schedule.py check             what the daily job runs
       python3 schedule.py refresh           after an update: refresh the daily job, keep the schedule
Add --dry-run (or set SECOND_LOOK_DRY_RUN=1) to print scheduler, agent and notification actions
without running them.
"""
import argparse, datetime as dt, json, os, plistlib, re, shlex, shutil, subprocess, sys, tempfile

HOME = os.path.expanduser("~")
DIR = os.path.join(HOME, ".second-look")
STATE = os.path.join(DIR, "schedule.json")
PROFILE = os.path.join(DIR, "profile.md")
SKILL = os.path.join(HOME, ".agents", "skills", "second-look")
LABEL = "dev.secondlook.schedule"
PLIST = os.path.join(HOME, "Library", "LaunchAgents", LABEL + ".plist")
CRON_MARKER = "# second-look-schedule"
SCRIPT = os.path.abspath(__file__)
# The job runs a copy kept here: macOS blocks background jobs from reading ~/Documents and
# ~/Desktop, where a cloned skill may live.
JOB_SCRIPT = os.path.join(DIR, "schedule.py")
RETRY_DAYS = 2  # once due, notify or retry every 2 days until a review is recorded
STALE_EXPORT_DAYS = 90
# web apps that can't run the review: their history only arrives through these exports
EXPORTS = (("claude.ai", "claude/conversations.json"), ("ChatGPT", "chatgpt/conversations.json"),
           ("Gemini", "gemini/MyActivity.json"))
HEADLESS_TIMEOUT = 45 * 60
UPDATE_TIMEOUT = 5 * 60
IN_JOB = "SECOND_LOOK_IN_JOB"
INSTALLER = "https://raw.githubusercontent.com/txz8096/second-look/main/install.sh"
REPORT_NAME = re.compile(r"(\d{4}-\d{2}-\d{2})\.html")

HEADLESS_PROMPT = (
    "Run a full Second Look review using the skill at ~/.agents/skills/second-look (read its "
    "SKILL.md first). Nobody is watching this run, so don't ask questions, and end without one. Use available evidence "
    "for any missing profile details. Build and "
    "check the report, save it to ~/.second-look/reports/, save the full log entry, and run "
    "`python3 ~/.agents/skills/second-look/scripts/schedule.py reviewed`. Don't edit any file "
    "outside ~/.second-look."
)


def today():
    return dt.date.today()


def latest_report():
    """The newest full report as (date, path), or (None, None). Other files, like usage reports, don't count."""
    reports = os.path.join(DIR, "reports")
    if not os.path.isdir(reports):
        return None, None
    dates = [m.group(1) for m in (REPORT_NAME.fullmatch(f) for f in os.listdir(reports)) if m]
    if not dates:
        return None, None
    date = max(dates)
    return date, os.path.join(reports, date + ".html")


def unopened_report(s):
    """The path of a report a scheduled run saved that hasn't been opened yet, or None."""
    date, path = latest_report()
    return path if date and date > (s.get("report_opened") or "") else None


def mark_opened(report):
    """Record that a report was opened. open_in_browser calls this."""
    m = REPORT_NAME.fullmatch(os.path.basename(report))
    if not m or os.path.dirname(os.path.realpath(report)) != os.path.realpath(os.path.join(DIR, "reports")):
        return
    s = load()
    if m.group(1) > (s.get("report_opened") or ""):
        s["report_opened"] = m.group(1)
        save(s)


def stopped_review(log, before="9999"):
    """The date of the newest full review that stopped after its report was built, or None.

    log_entry.py leaves such a review's entry with an "Unfinished:" line, and marks it (scoped) when it left
    anything unread. `before` skips entries from that day on.
    """
    try:
        with open(log, encoding="utf-8") as f:
            entries = re.split(r"^(?=## \d{4}-\d{2}-\d{2}\b)", f.read(), flags=re.M)[1:]
    except OSError:
        return None
    return max((e[3:13] for e in entries if re.search(r"^Unfinished:", e, re.M)
                and "(scoped)" not in e.split("\n", 1)[0] and e[3:13] < before), default=None)


def every(days):
    return "every day" if days == 1 else "every %d days" % days


def load():
    if os.path.exists(STATE):
        with open(STATE) as f:
            return json.load(f)
    return {"enabled": False, "every_days": 14, "method": None, "last_review": None, "start": None,
            "last_attempt": None}


def save(s):
    os.makedirs(DIR, exist_ok=True)
    with open(STATE, "w") as f:
        json.dump(s, f, indent=2)


def next_due(s):
    # A review can predate opt-in when someone returns to the first report later.
    base = max(s.get("last_review") or "", s.get("start") or "")
    if not s.get("enabled") or not base:
        return None
    return dt.date.fromisoformat(base) + dt.timedelta(days=s["every_days"])


def run(cmd, dry, check=True):
    if dry:
        print("would run:", " ".join(cmd))
        return 0
    return subprocess.run(cmd, check=check, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode


def job_on(dry):
    """Run `check` daily at 10:00. Returns a short description of the job."""
    os.makedirs(DIR, exist_ok=True)
    if not (os.path.exists(JOB_SCRIPT) and os.path.samefile(SCRIPT, JOB_SCRIPT)):
        shutil.copy2(SCRIPT, JOB_SCRIPT)
    cmd = [sys.executable, JOB_SCRIPT, "check"]
    if sys.platform == "darwin":
        os.makedirs(os.path.dirname(PLIST), exist_ok=True)
        with open(PLIST, "wb") as f:
            plistlib.dump({"Label": LABEL, "ProgramArguments": cmd,
                           "StartCalendarInterval": {"Hour": 10, "Minute": 0}}, f)
        domain = "gui/%d" % os.getuid()
        run(["launchctl", "bootout", domain, PLIST], dry, check=False)
        run(["launchctl", "bootstrap", domain, PLIST], dry)
        return "launchd job " + PLIST
    if shutil.which("crontab"):
        line = "0 10 * * * %s %s" % (" ".join(cmd), CRON_MARKER)
        current = subprocess.run(["crontab", "-l"], capture_output=True, text=True).stdout
        lines = [l for l in current.splitlines() if CRON_MARKER not in l] + [line]
        if dry:
            print("would set crontab line:", line)
        else:
            subprocess.run(["crontab", "-"], input="\n".join(lines) + "\n", text=True, check=True)
        return "cron job (daily at 10:00)"
    return None


def job_off(dry):
    if sys.platform == "darwin":
        if os.path.exists(PLIST):
            run(["launchctl", "bootout", "gui/%d" % os.getuid(), PLIST], dry, check=False)
            if not dry:
                os.remove(PLIST)
    elif shutil.which("crontab"):
        current = subprocess.run(["crontab", "-l"], capture_output=True, text=True).stdout
        if CRON_MARKER in current:
            lines = [l for l in current.splitlines() if CRON_MARKER not in l]
            if dry:
                print("would remove the Second Look crontab line")
            else:
                subprocess.run(["crontab", "-"], input="\n".join(lines) + "\n", text=True, check=True)
    if os.path.exists(JOB_SCRIPT) and not os.path.samefile(SCRIPT, JOB_SCRIPT) and not dry:
        os.remove(JOB_SCRIPT)


def agent_command(agent, path):
    if agent == "claude":
        return [path, "-p", HEADLESS_PROMPT, "--permission-mode", "acceptEdits",
                # WebSearch and WebFetch are for the release scan, which Codex can already do
                "--allowedTools", "Read Glob Grep Write Edit Bash(python3 *) WebSearch WebFetch",
                # The user's own hooks would fire here too and can stall or interrupt an unattended run.
                # The session itself stays saved, so the user can find the review afterwards.
                "--settings", '{"disableAllHooks":true}',
                "--add-dir", DIR, SKILL]
    # `codex exec` never stops to ask, and workspace-write limits writes to DIR and temp folders.
    # Codex CLI 0.167 dropped --full-auto, which stood for the same sandbox.
    return [path, "exec", "--sandbox", "workspace-write", "--skip-git-repo-check", "-C", DIR, HEADLESS_PROMPT]


def set_profile_cadence(value):
    if not os.path.exists(PROFILE):
        return
    with open(PROFILE) as f:
        text = f.read()
    line = "cadence: " + value
    text = re.sub(r"(?m)^cadence:.*$", line, text) if re.search(r"(?m)^cadence:", text) else text.rstrip("\n") + "\n" + line + "\n"
    with open(PROFILE, "w") as f:
        f.write(text)


def notify(message, dry):
    if dry:
        print("would notify:", message)
        return
    if sys.platform == "darwin":
        script = 'display notification "%s" with title "Second Look"' % message.replace('"', "'")
        subprocess.run(["osascript", "-e", script], check=False)
    elif shutil.which("notify-send"):
        subprocess.run(["notify-send", "Second Look", message], check=False)
    else:
        print(message)


def open_in_browser(report, dry=False):
    """Open a report in the user's own browser and record it as opened. Returns True if it opened.

    Prints the command to run by hand when it can't open one.
    """
    if dry:
        print("would open:", report)
        return True
    try:
        mark_opened(report)
    except (OSError, ValueError):
        pass  # opening the report matters more than remembering it
    if sys.platform == "darwin":
        cmd = ["open", report]
    elif sys.platform.startswith("win"):
        cmd = None
    else:
        cmd = ["xdg-open", report]
    try:
        if cmd is None:
            os.startfile(report)
        else:
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
        print(f"Opened {report} in your browser.")
        return True
    except (OSError, subprocess.SubprocessError):
        by_hand = f'start "" "{report}"' if cmd is None else shlex.join(cmd)
        print(f"Couldn't open a browser. Open it with: {by_hand}")
        return False


def stale_exports():
    """A reminder line for exports over STALE_EXPORT_DAYS old, or "" when all are fresh."""
    old = []
    for name, rel in EXPORTS:
        path = os.path.join(DIR, "exports", rel)
        if os.path.exists(path):
            age = (dt.datetime.now().timestamp() - os.path.getmtime(path)) / 86400
            if age > STALE_EXPORT_DAYS:
                old.append(name)
    if not old:
        return ""
    names = old[0] if len(old) == 1 else ", ".join(old[:-1]) + " and " + old[-1]
    return (" Your %s export is over %d days old. Download a fresh one, then ask your assistant "
            "to add it." % (names, STALE_EXPORT_DAYS))


def ready_message(opened=False):
    date, _ = latest_report()
    saved = "Saved as %s.html in ~/.second-look/reports." % date if date else "Saved in ~/.second-look/reports."
    if opened:
        return "Your review is ready and open in your browser. " + saved
    return "Your review is ready. Ask your assistant for a Second Look to go through it. " + saved


def installed_revision():
    try:
        with open(os.path.join(SKILL, "revision.json")) as f:
            return json.load(f)["revision"]
    except (OSError, ValueError, KeyError):
        return None


def update_skill(out, dry=False):
    """Before a scheduled review, install a newer shared skill from main. Returns the new revision or None.

    A failed check or install leaves the installed copy in place, so the review still runs.
    """
    checker = os.path.join(SKILL, "scripts", "check_update.py")
    if not os.path.exists(checker):
        return None
    try:
        found = json.loads(subprocess.run([sys.executable, checker, "main"], capture_output=True,
                                          text=True, timeout=60).stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        found = {"status": "unavailable"}
    if found.get("status") != "available":
        out.write("Update check: %s.\n" % found.get("status", "unavailable"))
        return None
    if dry:
        print("would update Second Look to revision %s" % found["revision"])
        return found["revision"]
    before = installed_revision()
    try:
        with tempfile.TemporaryDirectory() as tmp:
            installer = os.path.join(tmp, "install.sh")
            subprocess.run(["curl", "-fsSL", "-o", installer, INSTALLER], check=True, timeout=UPDATE_TIMEOUT,
                           stdout=out, stderr=subprocess.STDOUT)
            # IN_JOB stops the installer's `refresh` from reloading the launchd job running this code
            subprocess.run(["bash", installer, "--no-retention"], cwd=tmp, check=True, timeout=UPDATE_TIMEOUT,
                           stdout=out, stderr=subprocess.STDOUT, env=dict(os.environ, **{IN_JOB: "1"}))
    except (OSError, subprocess.SubprocessError) as e:
        out.write("Update failed, reviewing with the installed copy: %s\n" % e)
        return None
    after = installed_revision()
    if after is None or before is not None and after <= before:
        out.write("Update didn't change the installed revision (%s).\n" % after)
        return None
    out.write("Updated Second Look from revision %s to %s.\n" % (before, after))
    return after


def run_headless(s, dry):
    cmd = agent_command(s["agent"], s["agent_path"])
    if dry:
        update_skill(sys.stdout, dry)
        print("would run:", " ".join(cmd[:2]), "...")
        _, report = latest_report()
        notify(ready_message(bool(report) and open_in_browser(report, dry)) + stale_exports(), dry)
        return
    os.makedirs(os.path.join(DIR, "reports"), exist_ok=True)
    log = os.path.join(DIR, "reports", "run-%s.log" % today().isoformat())
    with open(log, "w") as out:
        update_skill(out)
        out.flush()
        try:
            code = subprocess.run(cmd, cwd=DIR, stdout=out, stderr=subprocess.STDOUT,
                                  timeout=HEADLESS_TIMEOUT).returncode
        except (OSError, subprocess.TimeoutExpired) as e:
            out.write("\n%s\n" % e)
            code = 1
    if code == 0 and load().get("last_review") == today().isoformat():
        _, report = latest_report()
        notify(ready_message(bool(report) and open_in_browser(report, dry)) + stale_exports(), dry)
    else:
        notify("Your scheduled review didn't finish. Ask your assistant for a Second Look. Details: " + log, dry)


def status(s):
    due = next_due(s)
    stopped = stopped_review(os.path.join(DIR, "log.md"))
    return {"enabled": bool(s.get("enabled")), "every_days": s["every_days"], "method": s.get("method"),
            "app": s.get("app"), "agent": s.get("agent"), "last_review": s.get("last_review"),
            # only where the next review's window starts: the due day and the daily job go by last_review
            "stopped_review": stopped if stopped and stopped > (s.get("last_review") or "") else None,
            "next_due": due.isoformat() if due else None, "unopened_report": unopened_report(s)}


def main():
    ap = argparse.ArgumentParser(description="Recurring Second Look reviews.")
    ap.add_argument("command", choices=["set", "off", "status", "reviewed", "check", "refresh"])
    ap.add_argument("--days", type=int, help="with set: days between reviews (1-365)")
    ap.add_argument("--method", choices=["app", "headless", "notify"], help="with set: how reviews recur")
    ap.add_argument("--app", help='with set --method app: which app, e.g. "Claude desktop" or "Codex app"')
    ap.add_argument("--agent", choices=["claude", "codex"], help="with set --method headless: which CLI runs it")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    a.dry_run = a.dry_run or os.environ.get("SECOND_LOOK_DRY_RUN") == "1"
    s = load()

    if a.command == "set":
        if not a.days or not 1 <= a.days <= 365:
            sys.exit("set needs --days between 1 and 365")
        method = a.method or s.get("method") or "notify"
        update = dict(enabled=True, every_days=a.days, method=method, last_attempt=None)
        if not s.get("enabled") or not s.get("start"):
            update["start"] = today().isoformat()
        if method == "app":
            job_off(a.dry_run)
            update["app"] = a.app or s.get("app") or "the app's scheduled tasks"
            where = "a scheduled task in " + update["app"]
        else:
            if method == "headless":
                agent = a.agent or s.get("agent") or "claude"
                path = shutil.which(agent)
                if not path:
                    sys.exit("Couldn't find the %s command. Use --method notify instead." % agent)
                update.update(agent=agent, agent_path=path)
            job = job_on(a.dry_run)
            if not job:
                sys.exit("No scheduler found (needs macOS launchd or cron).")
            where = job
        s.update(update)
        save(s)
        set_profile_cadence(every(a.days))
        kind = {"app": "Reviews run", "headless": "Reviews run in the background", "notify": "Reminders"}[method]
        print("%s %s, next on %s (%s)." % (kind, every(a.days), next_due(s), where))
    elif a.command == "off":
        job_off(a.dry_run)
        was_app = s.get("method") == "app"
        s.update(enabled=False, last_attempt=None)
        save(s)
        set_profile_cadence("off")
        print("Recurring reviews off." + (" Also delete the scheduled task in %s." % s.get("app") if was_app else ""))
    elif a.command == "status":
        print(json.dumps(status(s), indent=2))
    elif a.command == "reviewed":
        s.update(last_review=today().isoformat(), last_attempt=None)
        save(s)
        due = next_due(s)
        print("Review recorded." + (" Next one on %s." % due if due else ""))
    elif a.command == "refresh":
        if os.environ.get(IN_JOB) == "1":
            # the daily job is updating itself: swap in the new script, keep the job running
            if os.path.exists(JOB_SCRIPT) and not os.path.samefile(SCRIPT, JOB_SCRIPT) and not a.dry_run:
                shutil.copy2(SCRIPT, JOB_SCRIPT)
        elif s.get("enabled") and s.get("method") in ("headless", "notify"):
            if os.path.exists(JOB_SCRIPT) and not os.path.samefile(SCRIPT, JOB_SCRIPT):
                os.remove(JOB_SCRIPT)
            job_on(a.dry_run)
            print("Refreshed the daily job (%s)." % every(s["every_days"]))
    elif a.command == "check":
        due = next_due(s)
        if s.get("method") == "app" or not due or today() < due:
            return
        last = s.get("last_attempt")
        if last and (today() - dt.date.fromisoformat(last)).days < RETRY_DAYS:
            return
        if not a.dry_run:
            s["last_attempt"] = today().isoformat()
            save(s)
        if s.get("method") == "headless":
            run_headless(s, a.dry_run)
        else:
            notify("Your review is due. Ask your assistant for a Second Look." + stale_exports(), a.dry_run)


if __name__ == "__main__":
    main()
