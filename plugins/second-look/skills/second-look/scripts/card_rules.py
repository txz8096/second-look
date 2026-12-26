#!/usr/bin/env python3
"""The card rules a script can decide from the collector's numbers, in one place.

Each line here exists once. select_cards.py decides cards with them and check_report.py checks a finished
report with them, so a line changed here changes both. Nothing in this file reads a report or a session: it
takes the collector's saved output and a candidate's fields, and answers with a number or a yes or no.

    strong_signals          what the collector's numbers say needs a candidate
    mostly_done             most sessions already do the thing, so the evidence argues against a card
    habit_count,            a card names an app only when that app's sessions show the habit
    app_shows_habit
    helper_covered_by_long  the long-session card already covers the helper-agent card's saving
    helper_saving_field     the collector field the helper-agent card's saving comes from
"""

def number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


APP_NAMES = {"claude_ai": "Claude", "claude_code": "Claude Code", "codex": "Codex", "cursor": "Grok Build",
             "antigravity": "Antigravity", "chatgpt": "ChatGPT", "gemini_web": "Gemini"}

# metric blocks that carry their own rate: how many sessions already do the thing, out of those where it applies
RATE_BLOCKS = {
    "agent_checks": "sessions with edits where the agent ran a check, or for an unchecked-ship card, sessions that shipped and checked first",
    "cube.briefed": "new-work sessions that started with a brief",
    "cube.checked": "build sessions where you asked for a check",
    "last_4_weeks.briefed": "new-work sessions that started with a brief",
    "last_4_weeks.checked": "build sessions where you asked for a check",
}

# Strong signals in the collector's output. Each needs a candidate, kept or dropped with its reason.
LONG_SHARE_MIN = 0.1      # very long sessions take a tenth of usage or more
LIMIT_HITS_MIN = 1        # any 5-hour or weekly limit filled in the review period
FLAGGED_MIN = 3           # flagged corrections in one project, across FLAGGED_SESSIONS_MIN sessions (SKILL.md: 3 or more times across at least 2 sessions)
FLAGGED_SESSIONS_MIN = 2
PRINCIPLES_MIN = 3        # different corrections in one project behind one principles file (the author's line, 2026-12-25)
PRINCIPLES_SESSIONS_MIN = 2
BRIEFED_MAX = 0.5         # under half of new-work sessions started with a brief (a line we chose)
ASKED_CHECK_MAX = 0.25    # under a quarter of build sessions asked for a check (a line we chose)
REWORK_SESSIONS_MIN = 3   # sessions without a brief that were corrected or started over (a line we chose)
HABIT_SESSIONS_MIN = 10   # sessions a habit's rate needs behind it (a line we chose)
READ_HEAVY_MIN = 0.1      # sessions crowded with lookups take a tenth of usage or more
LIGHT_SHARE_MIN = 0.05    # light sessions on the strongest model take 5% of usage or more


def block_of(evidence, names):
    """The first of names an evidence item cites, as the block itself or a field inside it."""
    for item in evidence:
        for name in names:
            if isinstance(item, str) and (item == name or item.startswith(name + ".")):
                return name
    return None


def strong_signals(data):
    """What the collector's own numbers say is worth a look: (what it is, the area it belongs to or None,
    the metric blocks a candidate would cite). A candidate in the area, or one citing a block, covers it."""
    block = lambda name: data.get(name) if isinstance(data.get(name), dict) else {}
    usage, signals = block("usage"), []
    share = usage.get("long_share")
    if number(share) and share >= LONG_SHARE_MIN:
        signals.append((f"very long sessions took {share:.0%} of usage (usage.long_share)", None,
                        ("usage.long_share", "usage.long_sessions", "usage.biggest", "last_4_weeks.long_session_share")))
    apps = block("limits").get("apps")
    full = []
    for app in apps if isinstance(apps, list) else []:
        if not isinstance(app, dict):
            continue
        weekly = app.get("weekly") if isinstance(app.get("weekly"), dict) else {}
        five, week = (n if number(n) else 0 for n in (app.get("since_review"), weekly.get("since_review")))
        if five + week >= LIMIT_HITS_MIN:
            full.append(f"{APP_NAMES.get(app.get('id'), app.get('id'))} filled its 5-hour limit {five} time{'s' * (five != 1)} and its weekly limit {week} time{'s' * (week != 1)}")
    if full:
        signals.append((" and ".join(full) + " in the period this review covers (limits)", None, ("limits", "usage.limit_hits")))
    projects = block("corrections").get("by_project")
    busy = [p for p in projects if isinstance(p, dict) and number(p.get("flagged")) and p["flagged"] >= FLAGGED_MIN
            and number(p.get("flagged_sessions")) and p["flagged_sessions"] >= FLAGGED_SESSIONS_MIN] if isinstance(projects, list) else []
    if busy:
        signals.append((f"{sum(p['flagged'] for p in busy)} flagged corrections in {len(busy)} project{'s' if len(busy) > 1 else ''} "
                        "with 3 or more across at least 2 sessions (corrections.by_project)", "corrections", ("corrections",)))
    briefed = block("last_4_weeks").get("briefed")
    if isinstance(briefed, dict) and number(briefed.get("now")) and briefed["now"] < BRIEFED_MAX \
            and number(briefed.get("sessions_now")) and briefed["sessions_now"] >= HABIT_SESSIONS_MIN:
        signals.append((f"{briefed['now']:.0%} of {briefed['sessions_now']} new-work sessions started with a brief in the last 4 weeks "
                        "(last_4_weeks.briefed)", "briefing", ("last_4_weeks.briefed",)))
    heavy = block("delegation").get("read_heavy_usage_share")
    if number(heavy) and heavy >= READ_HEAVY_MIN:
        signals.append((f"sessions crowded with lookups took {heavy:.0%} of usage (delegation.read_heavy_usage_share)",
                        "delegation", ("delegation",)))
    strongest = block("usage").get("strongest_light")
    light = strongest.get("light_share") if isinstance(strongest, dict) else None
    if number(light) and light >= LIGHT_SHARE_MIN and strongest.get("level") != "cheapest":
        signals.append((f"light sessions on the strongest model took {light:.0%} of usage (usage.strongest_light)", None,
                        ("usage.strongest_light", "usage.models")))
    return signals


def whole_percent(share):
    """A collector share (3 decimals) as a whole percent, half up, so 0.5% is 1% and not Python's round-to-even 0%."""
    return (round(share * 1000) + 5) // 10


def habit_count(candidate, agent_checks):
    """The cube fields that count a candidate's habit for each app, as (sessions that already do it, sessions where it
    applies, what those sessions are, what they already do), or None when nothing counts it. A verification candidate
    is about the user's own checks or the agent's, and its already_done says which."""
    if candidate.get("area") == "briefing":
        return "briefed", "briefable", "new-work session", "started with a brief"
    done = candidate.get("already_done")
    if candidate.get("area") != "verification" or not isinstance(done, list):
        return None
    evidence = candidate.get("evidence") if isinstance(candidate.get("evidence"), list) else []
    agent_rates = [[agent_checks.get("agent_checked"), agent_checks.get("sessions_with_edits")],
                   [agent_checks.get("shipped_checked"), agent_checks.get("sessions_shipped")]]
    if block_of(evidence, ("agent_checks",)) or done in agent_rates:
        return "agent_checked", "edited", "session with edits", "ran a check"
    return "checked", "build", "build session", "asked for a check"


def mostly_done(done):
    """already_done is [sessions that already do it, sessions where it applies]. More than half already do it, so the
    candidate's own evidence argues against a card ("Only cards that hold up" in SKILL.md)."""
    return done[0] * 2 > done[1]


def app_shows_habit(n, done, of):
    """Whether one app's sessions show a habit worth a card. n is that app's totals from the all-history run's cube;
    done and of are the fields habit_count names. Yes when some session where it applies didn't do it, or an agent
    change shipped unchecked. Also yes when nothing counts it for this app, so the card's app is left alone: rows from
    before a count existed lack it, and the agent's checks are counted only in apps that log its tool calls."""
    uncounted = of not in n or (done == "agent_checked" and not n.get("logged"))
    return bool(uncounted or n.get(of, 0) > n.get(done, 0) or (done == "agent_checked" and n.get("unchecked_ships")))


def helper_covered_by_long(own, long_cards):
    """The helper-agent (delegation) candidate is dropped when a long-session card is kept and the saving it would add,
    delegation.lookup_carry_share_without_long, rounds to 0% ("Delegation" in SKILL.md)."""
    return bool(long_cards and isinstance(own, (int, float)) and whole_percent(own) == 0)


def helper_saving_field(beside_long):
    """The delegation field the helper-agent card's saving comes from: beside a long-session card that gives a usage
    saving, the part that card's re-reading doesn't already count."""
    return "lookup_carry_share_without_long" if beside_long else "lookup_carry_share"
