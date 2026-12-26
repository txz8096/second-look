#!/usr/bin/env python3
"""Decide the recommendation cards that counts can decide, from the collector's saved runs.

Run it after both collector runs and before writing the candidate record:

    python3 scripts/select_cards.py --evidence <evidence.json> --evidence <history.json>

It prints one row for each line below. `kept` and `dropped` are settled by the numbers. `open` means the numbers
raise the question and the review answers it. The same runs give the same rows in every app, and check_report.py
works them out again and holds the candidate record to them ("Cards the numbers decide" in SKILL.md).
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from card_rules import (APP_NAMES, ASKED_CHECK_MAX, BRIEFED_MAX, HABIT_SESSIONS_MIN, LIGHT_SHARE_MIN, LONG_SHARE_MIN, READ_HEAVY_MIN,
                        REWORK_SESSIONS_MIN, block_of, helper_covered_by_long, mostly_done, number)

# each line's area, and the collector blocks a candidate for it cites, the row's own first
LINES = {
    "long_sessions": ("usage", ("usage.long_share", "usage.long_sessions", "usage.biggest", "last_4_weeks.long_session_share")),
    "model_mix": ("usage", ("usage.strongest_light", "usage.models")),
    "helper_agent": ("delegation", ("delegation",)),
    "briefing": ("briefing", ("cube.briefed", "last_4_weeks.briefed")),
    "output_checks": ("verification", ("cube.checked", "last_4_weeks.checked")),
    "unchecked_ships": ("verification", ("agent_checks",)),
}
# the only reasons a review may drop a card the numbers keep: what the counts can't show. Each one can be checked
DROPPED_BECAUSE = ("sessions_dont_show_it", "rule_already_saved", "too_few_sessions", "settled_last_review")


def block(run, name):
    return run.get(name) if isinstance(run.get(name), dict) else {}


def percent(share):
    """A share for a reason: one decimal, so a number just under its line doesn't read as the line."""
    return f"{share * 100:.1f}".rstrip("0").rstrip(".") + "%"


def window_counts(history, window, done, of):
    """{app: [sessions that do it, sessions where it applies]} for the review window's days."""
    first, last = window
    apps = {}
    for row in history.get("cube") or []:
        for day in row.get("days") or []:
            if first <= day["date"] <= last and day.get(of):
                n = apps.setdefault(row["source"], [0, 0])
                n[0] += day.get(done, 0)
                n[1] += day[of]
    return apps


def row(line, decision, reason, already_done=None, apps=None):
    area, cites = LINES[line]
    return {"line": line, "area": area, "evidence": [cites[0]], "decision": decision, "reason": reason,
            "already_done": already_done, "apps": apps}


def habit_row(line, history, window, done, of, limit, limit_words, sessions, did):
    """A habit card is kept when too few of the sessions where the habit applies show it."""
    apps = window_counts(history, window, done, of)
    did_it, total = (sum(n[i] for n in apps.values()) for i in (0, 1))
    if not total:
        return None
    said = f"{did_it} of {total} {sessions} {did} ({percent(did_it / total)})"
    if total < HABIT_SESSIONS_MIN:
        return row(line, "dropped", f"{said}: fewer than {HABIT_SESSIONS_MIN} sessions is too few to call a habit", [did_it, total])
    if did_it / total >= limit:
        return row(line, "dropped", f"{said}: the line is under {limit_words}", [did_it, total])
    return row(line, "kept", f"{said}: under {limit_words}", [did_it, total],
               sorted(app for app, (n, d) in apps.items() if n < d))


def briefing_row(history, window):
    """Few briefs is no reason for a card on its own: sessions without one also have to show rework."""
    found = habit_row("briefing", history, window, "briefed", "briefable", BRIEFED_MAX, "half",
                      "new-work sessions", "started with a brief")
    if not found or found["decision"] == "dropped":
        return found
    briefed, total = found["already_done"]
    redone = {app: n for app, (n, _) in window_counts(history, window, "unbriefed_rework", "briefable").items() if n}
    reworked = sum(redone.values())
    said = f"{found['reason']}. {reworked} of the {total - briefed} without one were corrected or started over"
    # days saved before this was counted, whose logs are gone, say nothing either way
    unknown = sum(day["briefable"] - day.get("briefed", 0) for r in history.get("cube") or [] for day in r.get("days") or []
                  if window[0] <= day["date"] <= window[1] and day.get("briefable") and "unbriefed_rework" not in day)
    if unknown:
        said += f" ({unknown} saved before this was counted aren't included)"
    if reworked < REWORK_SESSIONS_MIN:
        return row("briefing", "dropped", f"{said}: fewer than {REWORK_SESSIONS_MIN} is too few to say it costs them", found["already_done"])
    return {**found, "reason": f"{said}: the line is {REWORK_SESSIONS_MIN}", "apps": sorted(redone)}


def select(window_run, history):
    """The rows for one review. window_run is the review-window run; history is the available-history run."""
    usage, rows = block(window_run, "usage"), []
    share = usage.get("long_share")
    long_kept = number(share) and share >= LONG_SHARE_MIN
    if number(share):
        rows.append(row("long_sessions", "kept" if long_kept else "dropped",
                        f"very long sessions took {percent(share)} of usage: the line is a tenth"))

    light = block(usage, "strongest_light")
    if number(light.get("light_share")):
        over = light["light_share"] >= LIGHT_SHARE_MIN and light.get("level") != "cheapest"
        why = ("only the cheapest model was ranked" if light.get("level") == "cheapest" else "the line is 5%")
        rows.append(row("model_mix", "kept" if over else "dropped",
                        f"light sessions on the strongest model took {percent(light['light_share'])} of usage: {why}"))

    helpers = block(window_run, "delegation")
    heavy, own = helpers.get("read_heavy_usage_share"), helpers.get("lookup_carry_share_without_long")
    if number(heavy):
        # the long-session card would cover this one, whether that card is new or was carried onto the page
        covered = {"covered_by": "long_sessions"} if helper_covered_by_long(own, True) else {}
        said = f"sessions crowded with lookups took {percent(heavy)} of usage"
        if heavy < READ_HEAVY_MIN:
            rows.append(row("helper_agent", "dropped", f"{said}: the line is a tenth"))
        elif helper_covered_by_long(own, long_kept):
            rows.append({**row("helper_agent", "dropped", f"{said}, but a helper agent would save only {percent(own)} beyond the long-session card"), **covered})
        else:
            rows.append({**row("helper_agent", "kept", f"{said}: the line is a tenth"), **covered})

    dates = block(window_run, "preflight")
    window = (dates.get("from"), dates.get("to"))
    if all(isinstance(d, str) for d in window):
        rows += filter(None, (
            briefing_row(history, window),
            habit_row("output_checks", history, window, "checked", "build", ASKED_CHECK_MAX, "a quarter",
                      "build sessions", "asked for a check")))

    checks = block(window_run, "agent_checks")
    shipped, checked = checks.get("sessions_shipped"), checks.get("shipped_checked")
    if checks.get("unchecked_ships") and number(shipped) and number(checked) and shipped:
        said = f"{checked} of {shipped} sessions that shipped code checked it first"
        rows.append(row("unchecked_ships", "dropped", f"{said}: more than half already do", [checked, shipped]) if mostly_done([checked, shipped])
                    else row("unchecked_ships", "open", f"{said}: half or fewer", [checked, shipped]))
    return rows


def dropped_problem(line, candidate, page):
    """Why this candidate's dropped_because doesn't hold, or None when it does."""
    because, cited = candidate.get("dropped_because"), candidate.get("evidence")
    if because == "sessions_dont_show_it":
        opened = {e for e in cited if isinstance(e, str) and e in page["ids"]} if isinstance(cited, list) else set()
        return None if len(opened) >= 2 else "cite at least two sessions you opened, by the IDs the collector lists"
    if because == "rule_already_saved":
        rule = candidate.get("existing_rule")
        held = isinstance(rule, dict) and all(isinstance(rule.get(k), str) and rule[k].strip() for k in ("file", "rule"))
        # a project's file can be named by a relative path, which can't be looked up from here
        if held and rule["file"].startswith(("/", "~")):
            held = os.path.isfile(os.path.expanduser(rule["file"]))
        return None if held else "give the instruction file and the line in it that holds the rule in existing_rule"
    if because == "too_few_sessions":
        return None if page["sparse"] else 'this reason is only for a page in the "sparse" state'
    if because == "settled_last_review":
        return None if candidate.get("settled_as") in page["settled"] else \
            'give settled_as, the recommendation\'s name as it reads under "Keep doing these" or "You can stop these" on this page'
    return f"write its card, or give dropped_because as one of {', '.join(DROPPED_BECAUSE)}"


def record_problems(record, rows, page=None):
    """Where a candidate record departs from the rows. The review may drop a kept card for a reason in DROPPED_BECAUSE;
    it may not keep a dropped one, change a count, name other apps or leave a row out. A card brought back from the
    last review, or kept from a first report, comes back whatever this review counts, so the rows don't judge it.
    page is what the report shows: carried (cards with that pill), sparse, settled (names under "Keep doing these" and
    "You can stop these"), ids (sessions the collector listed), apps ({card: the apps it names}), full_year (the older
    sessions were added to a first report) and edits_checked ([sessions that checked, sessions with edits])."""
    page = {"carried": (), "sparse": False, "settled": (), "ids": set(), "apps": {}, "full_year": False,
            "edits_checked": None, **(page or {})}
    if (record.get("review") or {}).get("only"):
        return []   # narrowed to some apps, projects or work, and the counts cover everything
    candidates = [c for c in record["candidates"] if isinstance(c, dict)]
    is_kept = lambda c: c.get("decision") == "kept"
    cited = lambda c: c["evidence"] if isinstance(c.get("evidence"), list) else []
    from_first = lambda c: page["full_year"] and bool(c.get("from_first_report"))
    # no row counts sessions whose edits went untested, so a card on that rate names no line
    untested = lambda c: page["edits_checked"] is not None and c.get("already_done") == page["edits_checked"] and block_of(cited(c), ("agent_checks",))
    left_alone = lambda c: from_first(c) or is_kept(c) and (bool(c.get("from_last_review")) or c.get("card") in page["carried"])
    problems = [f"a candidate has line {json.dumps(c['line'])}, which select_cards.py doesn't print; use line only for its rows"
                for c in candidates if "line" in c and c["line"] not in LINES]
    by_line = {want["line"]: want for want in rows}
    for want in rows:
        line, cites = want["line"], LINES[want["line"]][1]
        if want.get("covered_by"):   # settled by the page: a covering card can be dropped, or carried onto it
            cover = want["covered_by"]
            there = any(is_kept(c) and (c.get("line") == cover or c.get("area") != want["area"] and block_of(cited(c), LINES[cover][1][:2])) for c in candidates)
            if there and want["decision"] == "kept":
                want = {**want, "decision": "dropped", "reason": "the long-session card on this page already covers its saving"}
            elif not there and want["decision"] == "dropped":
                want = {**want, "decision": "open"}
        mine = [c for c in candidates if c.get("line") == line]
        if not mine and not any(from_first(c) and c.get("area") == want["area"] for c in candidates):
            problems.append(f"no candidate has line {line}. select_cards.py says {want['decision']}: {want['reason']}. Copy its row into the record")
        for c in mine:
            if left_alone(c):
                continue
            if is_kept(c) and want["decision"] == "dropped":
                problems.append(f"the {line} candidate is kept, but select_cards.py drops it: {want['reason']}. Take its card off the page")
            elif not is_kept(c) and want["decision"] == "kept":
                why = dropped_problem(line, c, page)
                if why:
                    problems.append(f"the {line} candidate is dropped, but select_cards.py keeps it: {want['reason']}. To drop it, {why}"
                                    if c.get("dropped_because") in DROPPED_BECAUSE else
                                    f"the {line} candidate is dropped, but select_cards.py keeps it: {want['reason']}. Next, {why}")
            if is_kept(c) and want["already_done"] is not None and c.get("already_done") != want["already_done"]:
                problems.append(f"the {line} candidate has already_done {json.dumps(c.get('already_done'))}, but select_cards.py counts "
                                f"{json.dumps(want['already_done'])}. Copy the row's number")
        for c in candidates:
            if want["decision"] == "dropped" and is_kept(c) and "line" not in c and not left_alone(c) and not untested(c) \
                    and block_of(cited(c), cites) and not block_of(cited(c), ("usage.limit_hits",)):
                problems.append(f"a kept candidate cites {block_of(cited(c), cites)} without its line, but select_cards.py drops {line}: {want['reason']}")
    # in these areas every card rests on a row, so one that names none would slip past it
    for area in ("briefing", "delegation", "verification"):
        lines = [r["line"] for r in rows if r["area"] == area]
        if lines and any(c.get("area") == area and is_kept(c) and "line" not in c and not left_alone(c) and not untested(c) for c in candidates):
            problems.append(f"a kept {area} candidate has no line; give the select_cards.py row it rests on ({' or '.join(lines)})")
    if rows and any(c.get("area") == "usage" and is_kept(c) and "line" not in c and not left_alone(c)
                    and all(isinstance(e, str) and ":" in e for e in cited(c)) for c in candidates):
        problems.append("a kept usage candidate cites only sessions; give its line, or cite the collector block that counts its share of usage")
    # a card that rests only on rows with counted apps names exactly those apps
    cards = {}
    for c in candidates:
        if is_kept(c):
            cards.setdefault(c.get("card"), []).append(None if left_alone(c) else (by_line.get(c.get("line")) or {}).get("apps"))
    for card, apps in sorted(cards.items(), key=str):
        if card in page["apps"] and None not in apps:
            want = set().union(*apps)
            if page["apps"][card] != want:
                say = lambda ids: ", ".join(APP_NAMES.get(i, i) for i in sorted(ids)) or "no app"
                problems.append(f"{card} names {say(page['apps'][card])}, but in this review's window the habit shows in {say(want)}. Name exactly those")
    return problems


def runs_of(paths):
    """(review-window run, available-history run) from the collector's saved files, told apart by the history run's
    cube. all_history can't tell them apart: a first review of a long history sets it on neither."""
    window_run = history = None
    for path in paths:
        with open(path, encoding="utf-8") as f:
            run = json.load(f)
        if "cube" in run:
            history = run
        else:
            window_run = run
    return window_run, history


def main():
    ap = argparse.ArgumentParser(description="Decide the recommendation cards that counts can decide.")
    ap.add_argument("--evidence", action="append", required=True, metavar="COLLECT_JSON",
                    help="collect.py output saved with --out: the review-window run and the available-history run")
    a = ap.parse_args()
    try:
        window_run, history = runs_of(a.evidence)
    except (OSError, ValueError) as error:
        sys.exit(f"Can't read the collector's output: {error}")
    if window_run is None or history is None:
        sys.exit("Pass both runs: the review-window run and the available-history run.")
    print(json.dumps({"cards": select(window_run, history)}, indent=1))


if __name__ == "__main__":
    main()
