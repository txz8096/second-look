#!/usr/bin/env python3
"""Check a report content file before it is placed in the report template.

Usage: python3 report_content.py CONTENT.json [--candidates CANDIDATES.json]

The review writes every piece of text the report shows into one JSON file, as
references/report-content.md describes. This checks its shape: required fields, allowed
values, the inline marks, the wording rules check_report.py applies to the page text (run here
per field), and, with --candidates, that the cards and skill rows agree with the candidate record. It prints each problem with the field it is in and
exits 1, or prints "Content check passed." Standard library only, no network calls.
"""
import argparse, datetime as dt, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_report  # noqa: E402  the wording rules, shared with the check on the filled report

VERSION = 1
MILESTONE_MAX = 25
CHIPS = ("Sure", "Likely", "Hunch")
APPS = ("codex", "claude-desktop", "copy")
OVERVIEW_STATES = ("full", "sparse", "sampled")
FINDINGS_STATES = ("available", "none", "sparse")
SKILLS_STATES = ("available", "none", "not_included", "unreadable")
FOLLOW_UP_GROUPS = ("keep", "revise", "drop")
MORE_TO_ACT_ON = ("fix_first", "schedule", "more_sessions")
NOTE_GROUPS = ("clear", "check", "delegate", "automate", "usage")
LIMIT_APPS = ("claude_code", "codex")
RULE_CELLS = ("yes", "no", "unknown")
SCHEDULE_STATES = ("on", "off")
RUNNERS = ("codex", "claude-desktop")
# the source ids the template's script can draw (check_report.py keeps the same list)
SOURCES = {"claude_ai", "claude_code", "codex", "cursor", "antigravity", "chatgpt", "gemini_web"}
# habits with a fixed definition (references/design-system.md, "Habit terms"); {{key}} or {{key|words}}
HABITS = ("briefed", "corrections", "restarts", "rules-retyped", "long-session", "checking", "helper")
# places in every report a link may point to; card ids are added per report
ANCHORS = {"overview", "part-1", "part-2", "part-3", "settings", "fix-first", "review-schedule",
           "scope-details", "trends", "limits", "automate-next"}
RETRO_CARD = "p-retro"   # the project retro card: always last, and it shows no saving
CARRIED_PILL = "From your last review"  # the pill on a card brought back from the last review (SKILL.md, "From your last review")
NUMBERED = re.compile(r"\b(?:recommendation|card) (?:\d+|one|two|three|four|five|six|seven|eight|nine|ten)\b", re.I)
CARD_ID = re.compile(r"^p-[a-z0-9]+(?:-[a-z0-9]+)*$")
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TAG = re.compile(r"</?[A-Za-z][A-Za-z0-9-]*(?:\s[^<>]*)?/?>")
TERM_MARK = re.compile(r"\{\{([^{}|]*)(?:\|([^{}]*))?\}\}")
LINK_MARK = re.compile(r"\[([^\[\]]+)\]\(([^()\s]+)\)")


class Checker:
    def __init__(self):
        self.problems = []
        self.links = []  # (path, target), checked once every card id is known

    def add(self, path, message):
        self.problems.append(f"{path}: {message}")

    def obj(self, value, path):
        if not isinstance(value, dict):
            self.add(path, "should be an object")
            return {}
        return value

    def items(self, value, path):
        if not isinstance(value, list):
            self.add(path, "should be a list")
            return []
        return value

    def choice(self, value, path, allowed):
        if value not in allowed:
            self.add(path, f"is {json.dumps(value)}; use one of {', '.join(allowed)}")
            return None
        return value

    def text(self, value, path, required=True, marks=True, lint=True, contrast=True):
        """A field the reader sees: plain text, with the three inline marks. lint=False for their
        own words (a quote) and for text the page doesn't show as prose; contrast=False for a rule's name."""
        if value is None and not required:
            return None
        if not isinstance(value, str) or not value.strip():
            self.add(path, "needs text")
            return None
        tag = TAG.search(value)
        if tag:
            self.add(path, f"has HTML ({tag[0]}); write plain text, the fill script does the markup")
        if marks:
            self.marks(value, path)
        elif "{{" in value or "}}" in value:
            self.add(path, "can't hold a habit term mark")
        if lint:
            self.wording(value, path, contrast)
        return value

    def wording(self, value, path, contrast=True):
        """The page text's word rules, for one field; a name in backticks is theirs, as <code> is on the page."""
        said = words(value, code=False)
        for word, why in check_report.lint_words(said):
            self.add(path, f'has "{word}": {why}. If it is a name or their own words, keep it: put a name in backticks and their words in curly quotes')
        if contrast:
            for phrase in check_report.contrast_phrases(said):
                self.add(path, f'"{phrase}" sets up a contrast with ", not"; state the point in one plain sentence')

    def marks(self, value, path):
        for m in TERM_MARK.finditer(value):
            key, words = m[1].strip(), m[2]
            if key not in HABITS:
                self.add(path, f"{{{{{m[1]}}}}} isn't a habit with a fixed definition; use one of {', '.join(HABITS)}, or plain words")
            if words is not None and not words.strip():
                self.add(path, f"{m[0]} has no words after |")
        rest = TERM_MARK.sub("", value)
        if "{{" in rest or "}}" in rest:
            self.add(path, "has an unclosed habit term mark; write {{habit}} or {{habit|your words}}")
        for m in LINK_MARK.finditer(value):
            self.links.append((path, m[2]))

    def prompt(self, value, path, app_name=None):
        """A prompt is the reader's to edit and send, so its text is kept as written, HTML included."""
        if not isinstance(value, str) or not value.strip():
            self.add(path, "needs the prompt text")
            return
        for message in check_report.prompt_problems(value, app_name):
            self.add(path, message)

    def lead_body(self, value, path, lint=True):
        value = self.obj(value, path)
        self.text(value.get("lead"), path + ".lead", lint=lint)
        self.text(value.get("body"), path + ".body", lint=lint)

    def inline(self, value, path):
        """An inline recommendation: one line saying what to ask which app, and its prompt."""
        value = self.obj(value, path)
        app = self.choice(value.get("app"), path + ".app", APPS)
        if app == "copy":
            self.text(value.get("app_name"), path + ".app_name", marks=False, lint=False)  # names the app; the button says Copy prompt
        self.text(value.get("line"), path + ".line")
        minutes = value.get("minutes")
        if minutes is not None and (type(minutes) is not int or minutes < 1):
            self.add(path + ".minutes", "should be a whole number of minutes, or left out")
        self.prompt(value.get("prompt"), path + ".prompt", value.get("app_name") if app == "copy" else None)


def validate(content, candidates=None):
    """Every problem in a content file, as "field: message" lines."""
    c = Checker()
    content = c.obj(content, "content")
    if content.get("version") != VERSION:
        c.add("version", f"should be {VERSION}")

    review = c.obj(content.get("review"), "review")
    if not (isinstance(review.get("date"), str) and DAY.match(review["date"]) and _day(review["date"])):
        c.add("review.date", 'should be the review day as "YYYY-MM-DD"')
    platform = c.choice(review.get("platform"), "review.platform", ("local", "claude_ai"))
    first = review.get("first_review")
    if not isinstance(first, bool):
        c.add("review.first_review", "should be true or false")

    cards = _recommendations(c, c.obj(content.get("recommendations"), "recommendations"))
    card_ids = [card.get("id") for card in cards if isinstance(card, dict)]
    findings_state = (content.get("recommendations") or {}).get("state") if isinstance(content.get("recommendations"), dict) else None
    _overview(c, c.obj(content.get("overview"), "overview"), platform, first, findings_state)
    _carried(c, content, cards, first, findings_state)
    skill_rows = _skills(c, c.obj(content.get("skills"), "skills"), set(card_ids))
    _habits(c, c.obj(content.get("habits"), "habits"), platform, set(card_ids))
    _settings(c, content, platform)

    if platform == "claude_ai":
        c.text(content.get("notes_for_next_review"), "notes_for_next_review", marks=False, lint=False)
    elif "notes_for_next_review" in content:
        c.add("notes_for_next_review", "is for claude.ai only; locally the profile and log are saved in ~/.second-look")

    anchors = ANCHORS | {i for i in card_ids if isinstance(i, str)}
    for path, target in c.links:
        if target.startswith("#"):
            if target[1:] not in anchors:
                c.add(path, f"links to {target}, which isn't in the report; link to a card id or one of #{', #'.join(sorted(ANCHORS))}")
        elif not target.startswith("https://"):
            c.add(path, f"links to {target}; link to a place in the report (#...) or an https:// page")

    if candidates is not None:
        _against_candidates(c, c.obj(candidates, "candidates"), card_ids, skill_rows)
    return c.problems


def _day(s):
    try:
        return dt.date.fromisoformat(s)
    except ValueError:
        return None


def _overview(c, o, platform, first, findings_state):
    state = c.choice(o.get("state"), "overview.state", OVERVIEW_STATES)
    if state == "sampled" and platform != "claude_ai":
        c.add("overview.state", '"sampled" is only for a claude.ai review read from a sample with no export')
    if (state == "sparse") != (findings_state == "sparse"):
        c.add("overview.state", 'set "sparse" together with recommendations.state "sparse": too few sessions for either')
    c.text(o.get("left_out"), "overview.left_out", required=False)
    c.lead_body(o.get("summary"), "overview.summary")

    follow = o.get("follow_up")
    if follow is None:
        if first is False:
            c.add("overview.follow_up", "is empty on a follow-up review; say how each recommendation from the last review went")
    else:
        if first is True:
            c.add("overview.follow_up", "should be null on a first review: there is no last review to follow up on")
        follow = c.obj(follow, "overview.follow_up")
        for key in follow:
            if key not in FOLLOW_UP_GROUPS:
                c.add(f"overview.follow_up.{key}", f"isn't a group; use {', '.join(FOLLOW_UP_GROUPS)}")
        if not any(isinstance(follow.get(g), list) and follow.get(g) for g in FOLLOW_UP_GROUPS):
            c.add("overview.follow_up", "has no recommendations in any group; use null on a first review")
        for g in FOLLOW_UP_GROUPS:
            for i, item in enumerate(c.items(follow.get(g, []), f"overview.follow_up.{g}")):
                p = f"overview.follow_up.{g}[{i}]"
                item = c.obj(item, p)
                for field in ("name", "result", "detail"):
                    c.text(item.get(field), f"{p}.{field}")
                if g == "keep" and isinstance(item.get("result"), str) and item["result"].lower().startswith("not tried"):
                    c.add(p, "wasn't tried yet, so it goes in revise (Try more), or in drop when this review stops it")

    if state in ("full", "sampled"):
        # a sampled review keeps the Recommendations and Skills rows; its Habits row is the template's fixed copy
        explore = c.obj(o.get("explore"), "overview.explore")
        for field in ("recommendations", "skills") + (("habits",) if state == "full" else ()):
            c.text(explore.get(field), f"overview.explore.{field}")
        if state == "sampled" and "habits" in explore:
            c.add("overview.explore.habits", "isn't used on a sampled review; the template's own row explains how to add the full history")
    elif "explore" in o and o["explore"] is not None:
        c.add("overview.explore", 'is hidden in the "sparse" state; leave it out')
    if state in ("sparse", "sampled"):
        inc = c.obj(o.get("includes"), "overview.includes")
        c.text(inc.get("line"), "overview.includes.line")
        for i, row in enumerate(c.items(inc.get("rows"), "overview.includes.rows")):
            row = c.obj(row, f"overview.includes.rows[{i}]")
            c.text(row.get("kind"), f"overview.includes.rows[{i}].kind", marks=False)
            if type(row.get("sessions")) is not int or row["sessions"] < 0:
                c.add(f"overview.includes.rows[{i}].sessions", "should be a session count")
        c.text(inc.get("note"), "overview.includes.note", required=False)
    elif "includes" in o:
        c.add("overview.includes", 'is only for the "sparse" and "sampled" states')


def _recommendations(c, r):
    state = c.choice(r.get("state"), "recommendations.state", FINDINGS_STATES)
    cards = c.items(r.get("cards", []), "recommendations.cards")
    if state == "available":
        c.lead_body(r.get("headline"), "recommendations.headline")
        if not cards:
            c.add("recommendations.cards", 'is empty; with nothing to recommend set state "none", or "sparse" when there are too few sessions')
    elif state in ("none", "sparse") and cards:
        c.add("recommendations.cards", f'should be empty in the "{state}" state')
    if state == "none":
        c.text(r.get("none_note"), "recommendations.none_note", required=False)
    elif r.get("none_note") is not None:
        c.add("recommendations.none_note", 'is only for the "none" state')

    more = c.items(r.get("more_to_act_on", []), "recommendations.more_to_act_on")
    for i, row in enumerate(more):
        c.choice(row, f"recommendations.more_to_act_on[{i}]", MORE_TO_ACT_ON)
    if more and not 1 <= len(cards) <= 2:
        c.add("recommendations.more_to_act_on", "shows only on a page with one or two cards; leave it empty")
    if len(set(map(str, more))) != len(more):
        c.add("recommendations.more_to_act_on", "lists a row twice")

    seen = set()
    for i, card in enumerate(cards):
        p = f"recommendations.cards[{i}]"
        card = c.obj(card, p)
        cid = card.get("id")
        if not (isinstance(cid, str) and CARD_ID.match(cid)):
            c.add(p + ".id", 'should look like "p-brief": p- and lowercase words joined by hyphens')
        elif cid in seen:
            c.add(p + ".id", f"{cid} is used by two cards")
        seen.add(cid)
        c.text(card.get("title"), p + ".title")
        c.choice(card.get("sure"), p + ".sure", CHIPS)
        apps = c.items(card.get("apps"), p + ".apps")
        if not apps:
            c.add(p + ".apps", "should name every app the card's evidence comes from")
        for j, app in enumerate(apps):
            c.text(app, f"{p}.apps[{j}]", marks=False)
        c.text(card.get("summary"), p + ".summary")
        ev = c.obj(card.get("evidence"), p + ".evidence")
        c.text(ev.get("text"), p + ".evidence.text")
        quote = ev.get("quote")
        if isinstance(quote, list):
            # one or two trimmed quotes of a correction, as SKILL.md allows
            if not 1 <= len(quote) <= 2:
                c.add(p + ".evidence.quote", f"holds {len(quote)} quotes; give one, or two as a list")
            for j, q in enumerate(quote):
                c.text(q, f"{p}.evidence.quote[{j}]", marks=False, lint=False)
        else:
            c.text(quote, p + ".evidence.quote", required=False, marks=False, lint=False)
        c.text(ev.get("quote_note"), p + ".evidence.quote_note", required=False)
        if ev.get("quote_note") is not None and ev.get("quote") is None:
            c.add(p + ".evidence.quote_note", "explains a quote, so it needs evidence.quote")
        rc = card.get("rule_comparison")
        if rc is not None:
            rc = c.obj(rc, p + ".rule_comparison")
            rc_apps = c.items(rc.get("apps"), p + ".rule_comparison.apps")
            if len(rc_apps) < 2:
                c.add(p + ".rule_comparison.apps", "compares two or more apps; leave rule_comparison null for a one-app card")
            for j, app in enumerate(rc_apps):
                c.text(app, f"{p}.rule_comparison.apps[{j}]", marks=False)
            rows = c.items(rc.get("rows"), p + ".rule_comparison.rows")
            if not rows:
                c.add(p + ".rule_comparison.rows", "needs at least one rule")
            for j, row in enumerate(rows):
                rp = f"{p}.rule_comparison.rows[{j}]"
                row = c.obj(row, rp)
                c.text(row.get("rule"), rp + ".rule", marks=False, contrast=False)
                has = c.items(row.get("has"), rp + ".has")
                if len(has) != len(rc_apps):
                    c.add(rp + ".has", f"has {len(has)} values for {len(rc_apps)} apps")
                for k, cell in enumerate(has):
                    c.choice(cell, f"{rp}.has[{k}]", RULE_CELLS)
        rec = c.obj(card.get("recommendation"), p + ".recommendation")
        rp = p + ".recommendation"
        app = c.choice(rec.get("app"), rp + ".app", APPS)
        if app == "copy":
            c.text(rec.get("app_name"), rp + ".app_name", marks=False, lint=False)
        c.text(rec.get("action"), rp + ".action")
        if cid == RETRO_CARD:
            # a retro's saving can't be counted beforehand, so the card gives none (SKILL.md, "Project retro")
            if i != len(cards) - 1:
                c.add(p + ".id", f"{RETRO_CARD} is the project retro card, which always comes last")
            if rec.get("saves") is not None:
                c.add(rp + ".saves", f"should be null on {RETRO_CARD}; the retro card shows no saving")
        else:
            saves = c.obj(rec.get("saves"), rp + ".saves")
            c.text(saves.get("text"), rp + ".saves.text")
            c.text(saves.get("how"), rp + ".saves.how", required=False)
        table = rec.get("table")
        if table is not None:
            table = c.obj(table, rp + ".table")
            head = c.items(table.get("head"), rp + ".table.head")
            for j, cell in enumerate(head):
                c.text(cell, f"{rp}.table.head[{j}]", marks=False)
            body = c.items(table.get("rows"), rp + ".table.rows")
            if not body:
                c.add(rp + ".table.rows", "needs at least one row")
            for j, row in enumerate(body):
                row = c.items(row, f"{rp}.table.rows[{j}]")
                if len(row) != len(head):
                    c.add(f"{rp}.table.rows[{j}]", f"has {len(row)} cells for {len(head)} columns")
                for k, cell in enumerate(row):
                    c.text(cell, f"{rp}.table.rows[{j}][{k}]")
        c.prompt(rec.get("prompt"), rp + ".prompt", rec.get("app_name") if app == "copy" else None)
    _card_words(c, cards)
    return cards


def _carried(c, content, cards, first, findings_state):
    """A recommendation from the last review that they should try more comes back as a card, marked with the
    "From your last review" pill, after every new card and before the project retro card. Its row under
    "Try more" names the card, and the script adds the "See card N" link."""
    carried, seen_new_after = [], False
    for i, card in enumerate(cards):
        if not isinstance(card, dict):
            continue
        p = f"recommendations.cards[{i}]"
        flag = card.get("from_last_review", False)
        if flag not in (True, False):
            c.add(p + ".from_last_review", "should be true for a card brought back from the last review, or left out")
            continue
        if flag and card.get("id") == RETRO_CARD:
            c.add(p + ".from_last_review", f"can't be set on {RETRO_CARD}: the project retro card isn't followed up, so it never comes back")
        elif flag:
            if first is True:
                c.add(p + ".from_last_review", "is for a later review; a first review has no last review to bring a card back from")
            carried.append((i, card.get("id")))
        elif carried and card.get("id") != RETRO_CARD and not seen_new_after:
            seen_new_after = True
            c.add(p, f"is a new card after {carried[-1][1]}, which is from the last review; new cards come first, then the ones "
                     f"from the last review, then {RETRO_CARD}")
    carried_ids = {cid for _, cid in carried}

    follow = (content.get("overview") or {}).get("follow_up")
    follow = follow if isinstance(follow, dict) else {}
    named = {}
    for g in FOLLOW_UP_GROUPS:
        items = follow.get(g)
        for j, item in enumerate(items if isinstance(items, list) else []):
            if not isinstance(item, dict):
                continue
            p = f"overview.follow_up.{g}[{j}]"
            target = item.get("card")
            if target is None:
                if g == "revise" and findings_state in ("available", "none"):
                    c.add(p + ".card", "is missing: a recommendation to try more comes back as a card in this report, marked as from your "
                                       "last review. Name that card's id here")
                continue
            if g != "revise":
                c.add(p + ".card", f"is only for revise (Try more); a recommendation in {g} gets no card again")
            elif target not in carried_ids:
                c.add(p + ".card", f"names {json.dumps(target)}, which isn't a card with from_last_review set")
            elif target in named:
                c.add(p + ".card", f"names {target}, which {named[target]} already names")
            else:
                named[target] = p
            if isinstance(item.get("detail"), str) and NUMBERED.search(item["detail"]):
                c.add(p + ".detail", f'says "{NUMBERED.search(item["detail"])[0]}"; leave the card out of the detail, since the '
                                     "script adds the \"See card N\" link")
    for i, cid in carried:
        if cid not in named and first is not True:
            c.add(f"recommendations.cards[{i}].from_last_review",
                  f"is set, but no recommendation under overview.follow_up.revise names {cid} in its card field")


def _card_words(c, cards):
    """The card checks check_report.py makes on the filled page, run on the fields they come from."""
    for i, card in enumerate(cards):
        if not isinstance(card, dict):
            continue
        p = f"recommendations.cards[{i}]"
        ev = card.get("evidence") if isinstance(card.get("evidence"), dict) else {}
        quotes = ev.get("quote") if isinstance(ev.get("quote"), list) else [ev.get("quote")]
        parts = [ev.get("text"), *quotes, ev.get("quote_note")]
        evidence = " ".join(words(t) for t in parts if isinstance(t, str))
        summary = words(card["summary"]) if isinstance(card.get("summary"), str) else ""
        for where, message in check_report.card_text_problems(summary, evidence):
            c.add(p + (".summary" if where == "summary" else ".evidence.text"), message)
        rec = card.get("recommendation") if isinstance(card.get("recommendation"), dict) else {}
        saves = rec.get("saves") if isinstance(rec.get("saves"), dict) else {}
        if isinstance(saves.get("text"), str):
            for message in check_report.saves_problems(words(saves["text"])):
                c.add(p + ".recommendation.saves.text", message)


def words(value, code=True):
    """A field as the reader reads it: marks turned into their words. code=False blanks a name in
    backticks, which the page sets in <code>."""
    value = re.sub(r"`([^`]+)`", (lambda m: m[1]) if code else " ", value)
    value = LINK_MARK.sub(lambda m: m[1], value)
    value = TERM_MARK.sub(lambda m: m[2] if m[2] is not None else m[1], value)
    return " ".join(value.split())


def _skills(c, s, card_ids):
    """Returns (skills named in fix rows, skills named in look rows, {skill: card} for fixes a card holds)."""
    state = c.choice(s.get("state"), "skills.state", SKILLS_STATES)
    fix_named, look_named, by_card = set(), set(), {}
    if state == "none":
        c.text(s.get("state_note"), "skills.state_note")
        for field in ("fix", "look"):
            if s.get(field):
                c.add(f"skills.{field}", 'should be empty when no skills were found')
        return fix_named, look_named, by_card
    if state == "unreadable":
        c.text(s.get("state_note"), "skills.state_note")
    else:
        c.text(s.get("state_note"), "skills.state_note", required=False)
    c.lead_body(s.get("headline"), "skills.headline")
    c.text(s.get("scan_line"), "skills.scan_line", required=False)

    for i, row in enumerate(c.items(s.get("fix", []), "skills.fix")):
        p = f"skills.fix[{i}]"
        row = c.obj(row, p)
        names = _skill_names(c, row, p)
        c.text(row.get("name"), p + ".name", marks=False)
        c.text(row.get("issue"), p + ".issue")
        c.text(row.get("why"), p + ".why", required=False)
        fix = c.obj(row.get("fix"), p + ".fix")
        if "card" in fix:
            if fix["card"] not in card_ids:
                c.add(p + ".fix.card", f"{fix['card']} isn't a card in this report")
            c.text(fix.get("line"), p + ".fix.line")
            for name in names:
                by_card[name] = fix["card"]
        else:
            c.inline(fix, p + ".fix")
        fix_named.update(names)

    for i, row in enumerate(c.items(s.get("look", []), "skills.look")):
        p = f"skills.look[{i}]"
        row = c.obj(row, p)
        look_named.update(_skill_names(c, row, p, allow_empty=True))
        c.text(row.get("issue"), p + ".issue")
        c.text(row.get("why"), p + ".why")
        c.choice(row.get("sure"), p + ".sure", CHIPS)
        nxt = row.get("next")
        if isinstance(nxt, str):
            c.text(nxt, p + ".next")
        else:
            c.inline(nxt, p + ".next")
    return fix_named, look_named, by_card


def _skill_names(c, row, path, allow_empty=False):
    names = c.items(row.get("skills"), path + ".skills")
    if not names and not allow_empty:
        c.add(path + ".skills", "should name the skill or skills this row is about")
    out = []
    for j, name in enumerate(names):
        if isinstance(name, str) and name.strip():
            out.append(name)
        else:
            c.add(f"{path}.skills[{j}]", "should be a skill name")
    return out


def _habits(c, h, platform, card_ids):
    notes = c.obj(h.get("notes", {}), "habits.notes")
    for key, note in notes.items():
        if key not in NOTE_GROUPS:
            c.add(f"habits.notes.{key}", f"isn't a chart group; use {', '.join(NOTE_GROUPS)}")
        # the charts draw these, and check_report.py leaves drawn chart text out of its word check
        c.lead_body(note, f"habits.notes.{key}", lint=False)

    for i, m in enumerate(c.items(h.get("milestones", []), "habits.milestones")):
        p = f"habits.milestones[{i}]"
        m = c.obj(m, p)
        week = m.get("week")
        day = _day(week) if isinstance(week, str) and DAY.match(week) else None
        if not day or day.weekday() != 0:
            c.add(p + ".week", 'should be the Monday of the week, as "YYYY-MM-DD"')
        label = c.text(m.get("label"), p + ".label", marks=False, lint=False)
        if label and len(label) >= MILESTONE_MAX:
            c.add(p + ".label", f"is {len(label)} characters; keep it under {MILESTONE_MAX}")

    automate = c.items(h.get("automate", []), "habits.automate")
    if platform == "claude_ai" and automate:
        c.add("habits.automate", "should be empty on claude.ai, which doesn't log how a session started")
    for i, row in enumerate(automate):
        p = f"habits.automate[{i}]"
        row = c.obj(row, p)
        c.text(row.get("ask"), p + ".ask", marks=False, lint=False)  # their own words, shown in quotes
        c.text(row.get("count"), p + ".count", marks=False)
        c.inline(row.get("recommendation"), p + ".recommendation")

    recs = c.obj(h.get("limit_recs", {}), "habits.limit_recs")
    if platform == "claude_ai" and recs:
        c.add("habits.limit_recs", "should be empty on claude.ai, where the limits section is hidden")
    for app, pairs in recs.items():
        p = f"habits.limit_recs.{app}"
        if app not in LIMIT_APPS:
            c.add(p, f"isn't an app with limits; use {', '.join(LIMIT_APPS)}")
        for j, pair in enumerate(c.items(pairs, p)):
            if not (isinstance(pair, list) and len(pair) == 2 and all(isinstance(x, str) and x.strip() for x in pair)):
                c.add(f"{p}[{j}]", 'should be ["<card id>", "<what it covers>"]')
            elif pair[0] not in card_ids:
                c.add(f"{p}[{j}]", f"{pair[0]} isn't a card in this report")

    if platform == "claude_ai":
        scope = c.items(h.get("scope"), "habits.scope")
        for i, src in enumerate(scope):
            src = c.obj(src, f"habits.scope[{i}]")
            if src.get("id") not in SOURCES:
                c.add(f"habits.scope[{i}].id", f"is {json.dumps(src.get('id'))}; use one of {', '.join(sorted(SOURCES))}")
            if not isinstance(src.get("state"), str):
                c.add(f"habits.scope[{i}].state", "needs the source's state")
    elif "scope" in h:
        c.add("habits.scope", "is for claude.ai only; locally the fill script copies scope from Second Look's saved run")


def _settings(c, content, platform):
    settings = c.obj(content.get("settings", {}), "settings")
    if platform != "claude_ai":
        if "schedule" in settings:
            c.add("settings.schedule", "is for claude.ai only; locally the fill script reads the schedule itself")
        return
    sched = settings.get("schedule")
    if sched is None:
        return  # the schedule is unknown, so the section is left out
    sched = c.obj(sched, "settings.schedule")
    state = c.choice(sched.get("state"), "settings.schedule.state", SCHEDULE_STATES)
    if state == "on":
        c.text(sched.get("summary"), "settings.schedule.summary")
        c.text(sched.get("how_to_manage"), "settings.schedule.how_to_manage", required=False)
    elif state == "off" and sched.get("runner") is not None:
        c.choice(sched.get("runner"), "settings.schedule.runner", RUNNERS)


def _against_candidates(c, record, card_ids, skill_rows):
    kept_cards = {}
    for i, cand in enumerate(record.get("candidates") or []):
        if isinstance(cand, dict) and cand.get("decision") == "kept":
            if not cand.get("card"):
                c.add(f"candidates[{i}]", f"{cand.get('id', 'a kept candidate')} is kept but names no card")
            else:
                kept_cards.setdefault(cand["card"], cand.get("id"))
    for i, cid in enumerate(card_ids):
        if cid not in kept_cards:
            c.add(f"recommendations.cards[{i}].id", f"{cid} has no kept candidate in the candidate record; every card rests on one")
    for cid, cand in kept_cards.items():
        if cid not in card_ids:
            c.add("recommendations.cards", f"has no card {cid}, which kept candidate {cand} points to")

    skills = record.get("skills")
    if not isinstance(skills, dict):
        return
    fix_named, look_named, by_card = skill_rows
    fix, look = set(skills.get("fix") or []), set(skills.get("look") or [])
    if fix_named != fix:
        c.add("skills.fix", _difference(fix_named, fix, "fix"))
    if look_named - fix_named != look:
        c.add("skills.look", _difference(look_named - fix_named, look, "look"))
    fixed_by_card = skills.get("fixed_by_card") or {}
    if by_card != fixed_by_card:
        c.add("skills.fix", f"rows that point to a card ({by_card or 'none'}) differ from the candidate record's skills.fixed_by_card ({fixed_by_card or 'none'})")


def _difference(named, listed, field):
    parts = []
    if named - listed:
        parts.append(f"rows name {', '.join(sorted(named - listed))}, which the candidate record's skills.{field} doesn't list")
    if listed - named:
        parts.append(f"the candidate record's skills.{field} lists {', '.join(sorted(listed - named))}, which no row names")
    return "; ".join(parts)


def kept_card_problems(content, first):
    """Adding older sessions to a first review never changes what the reader already acted on: the first
    report's cards stay first, in their order, word for word. New cards follow them."""
    cards = lambda c: [k for k in ((c.get("recommendations") or {}).get("cards") or []) if isinstance(k, dict)]
    before, now = cards(first), cards(content)
    problems = []
    for i, card in enumerate(before):
        where = f"recommendations.cards[{i}]"
        if i >= len(now) or now[i].get("id") != card.get("id"):
            at = next((j for j, k in enumerate(now) if k.get("id") == card.get("id")), None)
            problems.append(f"{where}: the first report's card {card.get('id')} belongs here, "
                            + (f"but it is at position {at}" if at is not None else "but it is missing")
                            + "; keep the first report's cards first and in their order, and add new cards after them")
        elif now[i] != card:
            changed = sorted(k for k in set(card) | set(now[i]) if card.get(k) != now[i].get(k))
            problems.append(f"{where}: {card.get('id')} differs from the first report in {', '.join(changed)}; "
                            "copy the card as it was, since the reader may be following it")
    return problems


def main():
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument("content")
    ap.add_argument("--candidates", help="the review's candidate record, to check that cards and skill rows agree with it")
    ap.add_argument("--keeps-cards-of", metavar="FIRST.content.json",
                    help="when older sessions are added to a first review: the first report's content file. Its "
                         "recommendation cards must come first here, in the same order and word for word")
    a = ap.parse_args()
    try:
        content = json.load(open(a.content, encoding="utf-8"))
        record = json.load(open(a.candidates, encoding="utf-8")) if a.candidates else None
    except (OSError, ValueError) as e:
        sys.exit(f"Can't read the file: {e}")
    problems = validate(content, record)
    if a.keeps_cards_of:
        try:
            first = json.load(open(a.keeps_cards_of, encoding="utf-8"))
        except (OSError, ValueError) as e:
            sys.exit(f"Can't read the file: {e}")
        problems += kept_card_problems(content, first)
    if problems:
        print("Content check failed:")
        for p in problems:
            print(" -", p)
        sys.exit(1)
    print("Content check passed.")


if __name__ == "__main__":
    main()
