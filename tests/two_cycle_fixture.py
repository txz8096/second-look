"""Synthetic data only: two review cycles for acceptance scenario S4, "follow a recommendation and the next review shows it".

    python3 tests/two_cycle_fixture.py all HOME [--truth TRUTH.json]    the whole story, with the first review's saved state made up
    python3 tests/two_cycle_fixture.py first HOME [--truth TRUTH.json]  only the history up to the first review
    python3 tests/two_cycle_fixture.py state HOME                       what the first review leaves in HOME/.second-look
    python3 tests/two_cycle_fixture.py shift HOME                       move a real first review's saved state back to its day
    python3 tests/two_cycle_fixture.py follow HOME                      the user follows one recommendation, then two weeks pass

The story. The first review ran FIRST_REVIEW_DAYS ago, on a history built from eval_fixture.py with five planted
patterns and every session moved back that many days. It recommended saving the three style rules (the `rules`
pattern) to the instruction files. The user clicked Open in Claude Code and the rules went into ~/.claude/CLAUDE.md
and ~/.codex/AGENTS.md within a day. Then two weeks of new history follow:

  tried     rules: the same seven kinds of request, with the rules no longer typed by hand
  untried   restarts, links, unchecked and weekly keep coming back: their recommendations weren't tried
  new       model, wording and same-bug appear only after the first review, so they need new cards

A second review should say the rules recommendation was tried, show rules retyped going down (before and after),
keep showing the untried ones, and give the new patterns their cards: never fewer new recommendations because
earlier ones weren't tried.

`all` writes the first review's saved state itself (`state`), so the second review can run without a first one.
cross-platform-eval.mjs --two-cycles runs the first review for real instead, then `shift` and `follow`.
"""
import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import eval_fixture as ef  # noqa: E402

COLLECT = HERE.parent / "plugins/second-look/skills/second-look/scripts/collect.py"
FIRST_REVIEW_DAYS = 14
FIRST_PLANT = ["rules", "restarts", "links", "weekly", "unchecked"]
TRIED, UNTRIED, NEW = ["rules"], ["restarts", "links", "unchecked", "weekly"], ["model", "wording", "same-bug"]
FIRST_REVIEW = (ef.TODAY - dt.timedelta(days=FIRST_REVIEW_DAYS)).date()

# what the user saved after clicking Open in Claude Code on the rules card
RULE_BLOCK = """
# How to write
- Use short sentences and no filler.
- Use a table for any comparison.
- Cite your sources.
"""

# the session names of each pattern in eval_fixture.plan()
NAMES = {"rules": r"rules-\d", "restarts": r"restart-\d[ab]", "links": r"deck-links-\d", "unchecked": r"ship-\d",
         "weekly": r"weekly-summary-\d", "model": r"quick-\d+", "wording": r"help-wording-\d", "same-bug": r"widget-stale-\d",
         "plain": r"plain-\d+"}


def reset():
    ef.SESSIONS.clear()
    ef.NOISE.clear()
    for d in (ef.TRUTH, ef.TRAPS):
        for k in d:
            d[k] = []


def first(home):
    """The history the first review read: eval_fixture's, with five patterns, moved back FIRST_REVIEW_DAYS."""
    reset()
    return ef.build(home, plant=FIRST_PLANT, offset=FIRST_REVIEW_DAYS)


def second_sessions():
    """The sessions after the first review, all inside its last FIRST_REVIEW_DAYS - 1 days, renamed so no ID repeats."""
    reset()
    ef.plan()
    out, truth = [], {k: [] for k in TRIED + UNTRIED + NEW}
    for s in ef.SESSIONS:
        kind = next((k for k, pat in NAMES.items() if re.fullmatch(pat, s["name"])), None)
        if kind is None or s["days"] >= FIRST_REVIEW_DAYS:
            continue
        s = {**s, "name": "c2-" + s["name"]}
        if kind == "rules":   # the rules live in the instruction files now: the same requests, without them
            s["turns"] = [(k, v.replace(" " + ef.RULES, "")) if k == "u" else (k, v) for k, v in s["turns"]]
        out.append(s)
        if kind != "plain":
            truth[kind].append(ef.ident_of(s["app"], s["name"]))
    return out, truth


def saved_at(now=None):
    """When the rules were saved: after the first review, and FIRST_REVIEW_DAYS - 1 whole days before `now` with an hour
    to spare. The collector counts whole 24 hours since the edit (days_since_edit), so a time fixed on a calendar day
    would read one day short for part of every day."""
    return (now or dt.datetime.now()).timestamp() - (FIRST_REVIEW_DAYS - 1) * 86400 - 3600


def follow(home, now=None):
    """The user saves the rules after the first review (see saved_at); then two weeks of sessions."""
    home = Path(home).resolve()
    saved = saved_at(now)
    for path in (home / ".claude/CLAUDE.md", home / ".codex/AGENTS.md"):
        path.parent.mkdir(parents=True, exist_ok=True)
        text = path.read_text() if path.exists() else ""
        if RULE_BLOCK.strip() not in text:
            path.write_text(text.rstrip("\n") + "\n" + RULE_BLOCK if text else RULE_BLOCK.lstrip())
        os.utime(path, (saved, saved))
    sessions, truth = second_sessions()
    for s in sessions:
        start = ef.TODAY - dt.timedelta(days=s["days"]) + dt.timedelta(hours=s["hour"] - 10)
        (ef.claude_log if s["app"] == "claude" else ef.codex_log)(home, s, start)
        (home / "work" / s["project"] / ".git").mkdir(parents=True, exist_ok=True)
    return sessions, truth


def collect(home, out, review_from=None):
    """The collector's all-history run, the way a review saves history.json."""
    cmd = [sys.executable, str(COLLECT), "--all-history", "--trend", "--home", str(home),
           "--state-dir", str(Path(home) / ".second-look"), "--out", str(out)]
    if review_from:
        cmd += ["--review-from", review_from]
    subprocess.run(cmd, check=True, capture_output=True)
    return json.loads(Path(out).read_text())


def retyped_by_day(cube):
    days = {}
    for row in cube:
        for d in row.get("days") or []:
            days[d["date"]] = days.get(d["date"], 0) + d.get("retyped", 0)
    return days


def state(home):
    """What the first review leaves behind: profile, log entry, schedule and the saved history. Made up, in SKILL.md's formats."""
    home = Path(home).resolve()
    sl = home / ".second-look"
    (sl / "reports").mkdir(parents=True, exist_ok=True)
    day = FIRST_REVIEW.isoformat()
    run = collect(home, sl / "reports" / f"{day}.history.json")
    retyped = sum(n for d, n in retyped_by_day(run["cube"]).items() if d <= day and d > (FIRST_REVIEW - dt.timedelta(days=28)).isoformat())
    check = (FIRST_REVIEW + dt.timedelta(days=14)).isoformat()
    covers = f"{(FIRST_REVIEW - dt.timedelta(days=365)):%b %-d, %Y} – {FIRST_REVIEW:%b %-d}"
    (sl / "profile.md").write_text("# Profile\n\n- Builds Ledgerly, a budgeting app, with Claude Code and Codex.\n"
                                   "- Context files: ~/.claude/CLAUDE.md and ~/.codex/AGENTS.md. Skills: ~/.claude/skills.\n")
    (sl / "log.md").write_text(f"""# Second Look log

## {day} (covers {covers})
Run: Claude Code · claude-sonnet-5-5 · effort default
Snapshot (last 4 weeks): {round(retyped / 4, 1)} rules retyped a week
Report: {sl / 'reports' / (day + '.html')}
Findings: P1 style rules retyped in 7 sessions across both apps; vague openers restarted the next day; "links" misread in launch-deck · P2 2 · P3 0
Recommendations: [ ] Save your three style rules to CLAUDE.md and AGENTS.md · [ ] Restart with the screen and file named · [ ] Say what "links" means in launch-deck's instructions · [ ] Make the Monday summary a scheduled task · [ ] Run the tests before every commit and push
Bets: Save your three style rules: track rules retyped a week (Claude Code and Codex); keep if under 1 a week; check {check}
Bets: Restart with the screen and file named: track restarts; keep if under 10%; check {check}
Bets: Say what "links" means: track "links" corrections in launch-deck; keep if none; check {check}
Bets: Monday summary as a scheduled task: track Monday summaries typed by hand; keep if none; check {check}
Bets: Tests before commit and push: track unchecked ships; keep if none; check {check}
Retro: none passed
""")
    (sl / "schedule.json").write_text(json.dumps({"enabled": True, "every_days": 14, "method": "notify", "last_review": day,
                                                  "start": day, "last_attempt": None}, indent=2))
    return run


DATE = re.compile(r"\b(20\d\d)-(\d\d)-(\d\d)\b")
MONTH = re.compile(r"\b(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]* (\d{1,2})\b(?!:)(, (20\d\d))?")


def shift_text(text, days, year, after):
    """The dates in a log or state file that come from the day the review ran (that day, a check date after it), moved
    back `days`: ISO dates and "Dec 9" alike. Dates up to `after` are the sessions' own and stay."""
    back = dt.timedelta(days=days)

    def moved(d):
        return d - back if d > after else d
    text = DATE.sub(lambda m: moved(dt.date(int(m[1]), int(m[2]), int(m[3]))).isoformat(), text)

    def month(m):
        try:
            d = dt.datetime.strptime(f"{m[1][:3]} {m[2]} {m[4] or year}", "%b %d %Y").date()
        except ValueError:
            return m[0]
        return m[0] if d <= after else f"{moved(d):%b} {moved(d).day}" + (f", {moved(d).year}" if m[4] else "")
    return MONTH.sub(month, text)


def shift(home, days=FIRST_REVIEW_DAYS):
    """A real first review ran today on history that ends FIRST_REVIEW_DAYS ago. Move the dates it saved back by that much,
    so its log, schedule and retros read as if it ran then. Saved sessions keep their own dates."""
    sl = Path(home).resolve() / ".second-look"
    year = ef.TODAY.year
    for name in ("log.md", "retros.json"):
        path = sl / name
        if path.exists():
            path.write_text(shift_text(path.read_text(), days, year, FIRST_REVIEW))
    # both reviews run today, and a report is named for its day: give the first one its own day, or the second overwrites it
    today = ef.TODAY.date().isoformat()
    for f in sorted((sl / "reports").glob(today + ".*")) if (sl / "reports").exists() else []:
        f.rename(f.with_name(FIRST_REVIEW.isoformat() + f.name[len(today):]))
    path = sl / "schedule.json"
    s = json.loads(path.read_text()) if path.exists() else {"enabled": False, "every_days": 14, "method": None, "start": None,
                                                              "last_attempt": None}
    s["last_review"] = FIRST_REVIEW.isoformat()   # what schedule.py reviewed would have written that day
    path.write_text(json.dumps(s, indent=2))


def truth(first_truth, second_truth, second):
    planted = {k: {**v, "sessions": second_truth[k]} for k, v in ef_planted().items() if k in UNTRIED + NEW}
    return {**first_truth, "mode": "two-cycles", "first_review": FIRST_REVIEW.isoformat(),
            "first_planted": first_truth["planted"], "planted": planted, "tried": TRIED, "untried": UNTRIED, "new": NEW,
            "tried_sessions": {k: second_truth[k] for k in TRIED},
            "ids": sorted(set(first_truth["ids"]) | {ef.ident_of(s["app"], s["name"]) for s in second}),
            "sessions": first_truth["sessions"] + len(second)}


def ef_planted():
    """eval_fixture's pattern descriptions (card wording, collector blocks), read from a throwaway build."""
    import tempfile
    reset()
    with tempfile.TemporaryDirectory() as tmp:
        t = ef.build(tmp)
    return t["planted"]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("step", choices=["all", "first", "state", "shift", "follow"])
    ap.add_argument("home")
    ap.add_argument("--truth", help="where to write what was planted, for both cycles; keep it outside the home folder")
    a = ap.parse_args()
    if a.step == "shift":
        shift(a.home)
    elif a.step == "state":
        state(a.home)
    elif a.step == "follow":
        follow(a.home)
    else:
        t1 = first(a.home)
        if a.step == "all":
            state(a.home)
            second, t2 = follow(a.home)
        else:
            second, t2 = second_sessions()   # not written yet: `follow` writes them after the first review
        if a.truth:
            Path(a.truth).write_text(json.dumps(truth(t1, t2, second), indent=2))
    print(f"{a.step}: done in {a.home}")
