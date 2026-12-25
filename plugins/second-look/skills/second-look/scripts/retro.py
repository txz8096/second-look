#!/usr/bin/env python3
"""Pick the project a retro card suggests looking back at.

Usage: python3 retro.py --collector RUN.json [--state-dir ~/.second-look] [--today YYYY-MM-DD] [--mark PROJECT]

Days are counted back from the day the collector run was made, so the answer is the same whenever this runs.

Reads the weekly cube from an all-history collector run (collect.py --all-history --trend) and
prints JSON: up to five candidate projects with their numbers, most recent first, the projects
still cooling down from an earlier suggestion, and card_apps, the apps the retro card names: the ones
the first candidate's sessions ran in. The user picks one in the retro. With --mark, after
the report that listed PROJECT first is delivered, it records the suggestion in
<state-dir>/retros.json so the same project waits for new sessions before it comes back.
Standard library only.

Every review uses this one script, so two apps given the same history suggest the same project.
"""
import argparse, collections, datetime as dt, json, os, sys

from card_rules import APP_NAMES

WINDOW_DAYS = 90         # sessions counted toward a project, back from today
RECENT_DAYS = 30         # a project needs a session this recent to count as recent
MIN_SESSIONS = 10        # inside the window
MIN_SPAN_DAYS = 14       # between its first and last session inside the window
COOLDOWN_SESSIONS = 10   # new sessions before a suggested project can be suggested again
CANDIDATES = 5


def typed(day):
    """Sessions someone started by hand: a schedule or headless run says nothing about how they work."""
    return day.get("sessions", 0) - day.get("unattended", 0)


def tally(cube, today):
    """{project: totals} from the cube's daily entries."""
    start = today - dt.timedelta(days=WINDOW_DAYS - 1)
    out = collections.defaultdict(lambda: {"sessions": 0, "corrections": 0, "restarts": 0, "total": 0,
                                           "dates": [], "apps": collections.Counter(), "label": ""})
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
    return out


def describe(project, p):
    apps = dict(sorted(p["apps"].items(), key=lambda kv: (-kv[1], kv[0])))
    return {
        "project": project, "label": p["label"], "sessions": p["sessions"],
        "corrections": p["corrections"], "restarts": p["restarts"],
        "per_session": round((p["corrections"] + p["restarts"]) / p["sessions"], 2),
        "first": min(p["dates"]).isoformat(), "last": max(p["dates"]).isoformat(),
        "apps": apps, "main_app": next(iter(apps)),
    }


def pick(cube, state, today, limit=CANDIDATES):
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
    eligible.sort(key=lambda r: (-dt.date.fromisoformat(r["last"]).toordinal(), -r["sessions"], r["label"]))
    cooling.sort(key=lambda r: r["label"])
    return {"candidates": eligible[:limit], "cooling": cooling,
            "card_apps": card_apps(eligible[0]) if eligible else None,
            "rule": f"At least {MIN_SESSIONS} sessions over {MIN_SPAN_DAYS}+ days in the last {WINDOW_DAYS}, one in the last "
                    f"{RECENT_DAYS}; up to {CANDIDATES}, the most recent session first; the project listed first waits for "
                    f"{COOLDOWN_SESSIONS} new sessions."}


def card_apps(candidate):
    """The apps the retro card names, as the report writes them: the ones this project's sessions ran in."""
    return sorted(APP_NAMES.get(app, app) for app in candidate["apps"] if app)


def run_day(run):
    """The day a collector run was made, or None when it doesn't say."""
    try:
        return dt.date.fromisoformat(str(run.get("generated"))[:10])
    except ValueError:
        return None


def before_mark(state, day):
    """(state as it was before the review of `day` marked its project, whether that is certain). A project marked on
    `day` is that review's own mark. One marked later overwrote what was there, so the state then can't be known."""
    projects = (state or {}).get("projects", {})
    later = [p for p, last in projects.items() if str(last.get("date", "")) > day.isoformat()]
    kept = {p: last for p, last in projects.items() if str(last.get("date", "")) < day.isoformat()}
    return {"projects": kept}, not later


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--collector", required=True, help="output of collect.py --all-history --trend")
    ap.add_argument("--state-dir", help="where retros.json lives, normally ~/.second-look")
    ap.add_argument("--today", type=dt.date.fromisoformat, help="default: the day the collector run was made")
    ap.add_argument("--mark", metavar="PROJECT", help="record that the delivered report listed PROJECT first")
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
    today = args.today or run_day(run) or dt.date.today()
    out = pick(run["cube"], state, today)
    if args.mark:
        if not path:
            sys.exit("--mark needs --state-dir")
        if not out["candidates"] or out["candidates"][0]["project"] != args.mark:
            sys.exit(f"{args.mark} isn't the first candidate; mark only the one the report listed first")
        p = out["candidates"][0]
        state.setdefault("projects", {})[args.mark] = {"date": today.isoformat(), "sessions_total": p["sessions_total"],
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
