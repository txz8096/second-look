#!/usr/bin/env python3
"""Pick the project a retro card suggests looking back at.

Usage: python3 retro.py --collector RUN.json [--state-dir ~/.second-look] [--today YYYY-MM-DD] [--mark PROJECT]

Reads the weekly cube from an all-history collector run (collect.py --all-history --trend) and
prints JSON: the suggested project with its numbers, up to two others, and the projects still
cooling down from an earlier suggestion. With --mark, after the report that suggested PROJECT is
delivered, it records the suggestion in <state-dir>/retros.json so the same project waits for
new sessions before it comes back. Standard library only.

Every review uses this one script, so two apps given the same history suggest the same project.
"""
import argparse, collections, datetime as dt, json, os, sys

WINDOW_DAYS = 90         # sessions counted toward a project, back from today
RECENT_DAYS = 30         # a project needs a session this recent to count as recent
MIN_SESSIONS = 10        # inside the window
MIN_SPAN_DAYS = 14       # between its first and last session inside the window
QUIET_DAYS = 7           # "wound down": the last 7 days run at under half the weekly pace
BEFORE_QUIET_DAYS = 21   # of the 3 weeks before them,
MIN_BEFORE_QUIET = 6     # which held at least 6 sessions
COOLDOWN_SESSIONS = 10   # new sessions before a suggested project can be suggested again
OTHERS = 2


def typed(day):
    """Sessions someone started by hand: a schedule or headless run says nothing about how they work."""
    return day.get("sessions", 0) - day.get("unattended", 0)


def tally(cube, today):
    """{project: totals} from the cube's daily entries."""
    start = today - dt.timedelta(days=WINDOW_DAYS - 1)
    quiet = today - dt.timedelta(days=QUIET_DAYS - 1)
    before = quiet - dt.timedelta(days=BEFORE_QUIET_DAYS)
    out = collections.defaultdict(lambda: {"sessions": 0, "corrections": 0, "restarts": 0, "total": 0,
                                           "dates": [], "apps": collections.Counter(), "quiet": 0, "before": 0, "label": ""})
    for row in cube:
        project = row.get("project") or ""
        if not project:
            continue
        p = out[project]
        p["label"] = p["label"] or row.get("project_label") or project
        for day in row.get("days") or []:
            n = typed(day)
            if n <= 0:
                continue
            p["total"] += n
            date = dt.date.fromisoformat(day["date"])
            if not start <= date <= today:
                continue
            p["sessions"] += n
            p["corrections"] += day.get("corrections", 0)
            p["restarts"] += day.get("restarts", 0)
            p["dates"].append(date)
            p["apps"][row.get("source", "")] += n
            if date >= quiet:
                p["quiet"] += n
            elif date >= before:
                p["before"] += n
    return out


def describe(project, p):
    pace = p["before"] / (BEFORE_QUIET_DAYS / 7)
    apps = dict(sorted(p["apps"].items(), key=lambda kv: (-kv[1], kv[0])))
    return {
        "project": project, "label": p["label"], "sessions": p["sessions"],
        "corrections": p["corrections"], "restarts": p["restarts"],
        "per_session": round((p["corrections"] + p["restarts"]) / p["sessions"], 2),
        "first": min(p["dates"]).isoformat(), "last": max(p["dates"]).isoformat(),
        "wound_down": p["before"] >= MIN_BEFORE_QUIET and p["quiet"] < pace / 2,
        "apps": apps, "main_app": next(iter(apps)),
    }


def pick(cube, state, today):
    seen = (state or {}).get("projects", {})
    eligible, cooling = [], []
    for project, p in tally(cube, today).items():
        if p["sessions"] < MIN_SESSIONS or not p["dates"]:
            continue
        if (max(p["dates"]) - min(p["dates"])).days < MIN_SPAN_DAYS:
            continue
        if (today - max(p["dates"])).days >= RECENT_DAYS:
            continue
        last = seen.get(project)
        if last is not None and p["total"] - last.get("sessions_total", 0) < COOLDOWN_SESSIONS:
            cooling.append({"project": project, "label": p["label"], "new_sessions": p["total"] - last.get("sessions_total", 0)})
            continue
        row = describe(project, p)
        row["sessions_total"] = p["total"]
        row["last_suggested"] = last
        eligible.append(row)
    eligible.sort(key=lambda r: (not r["wound_down"], -r["per_session"], -r["sessions"], r["label"]))
    cooling.sort(key=lambda r: r["label"])
    return {"pick": eligible[0] if eligible else None, "others": eligible[1:1 + OTHERS], "cooling": cooling,
            "rule": f"At least {MIN_SESSIONS} sessions over {MIN_SPAN_DAYS}+ days in the last {WINDOW_DAYS}, one in the last "
                    f"{RECENT_DAYS}; ranked by corrections plus restarts per session, a project that wound down in the last "
                    f"{QUIET_DAYS} days first; a suggested project waits for {COOLDOWN_SESSIONS} new sessions."}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--collector", required=True, help="output of collect.py --all-history --trend")
    ap.add_argument("--state-dir", help="where retros.json lives, normally ~/.second-look")
    ap.add_argument("--today", type=dt.date.fromisoformat, default=dt.date.today())
    ap.add_argument("--mark", metavar="PROJECT", help="record that the delivered report suggested PROJECT")
    args = ap.parse_args()
    with open(os.path.expanduser(args.collector), encoding="utf-8") as f:
        run = json.load(f)
    if not isinstance(run.get("cube"), list):
        sys.exit("This collector run has no weekly cube; use the run made with --all-history --trend.")
    path = os.path.join(os.path.expanduser(args.state_dir), "retros.json") if args.state_dir else None
    state = {}
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            state = json.load(f)
    out = pick(run["cube"], state, args.today)
    if args.mark:
        if not path:
            sys.exit("--mark needs --state-dir")
        if not out["pick"] or out["pick"]["project"] != args.mark:
            sys.exit(f"{args.mark} isn't the suggested project; mark only the one the report suggested")
        p = out["pick"]
        state.setdefault("projects", {})[args.mark] = {"date": args.today.isoformat(), "sessions_total": p["sessions_total"],
                                                       "sessions": p["sessions"], "per_session": p["per_session"]}
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2)
        os.replace(tmp, path)
        print(f"Recorded the retro suggestion for {p['label']}.")
        return
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
