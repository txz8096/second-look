#!/usr/bin/env python3
"""Check a Second Look report against the Second Look design system before publishing.

Usage: python3 check_report.py REPORT.html --candidates CANDIDATES.json --evidence COLLECT.json [--template report-template.html]
Exit 0 when it passes; prints each problem and exits 1 otherwise.
"""
import argparse, collections, datetime as dt, hashlib, html as htmllib, itertools, json, os, re, shutil, subprocess, sys, tempfile

from html.parser import HTMLParser

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import retro
import routines
import select_cards
from card_rules import (APP_NAMES, BRIEFED_MAX, HABIT_SESSIONS_MIN, FLAGGED_MIN, FLAGGED_SESSIONS_MIN, LIGHT_SHARE_MIN,   # noqa: F401
                        LIMIT_HITS_MIN, LONG_SHARE_MIN, PRINCIPLES_MIN, PRINCIPLES_SESSIONS_MIN, RATE_BLOCKS, READ_HEAVY_MIN, app_shows_habit, block_of, habit_count,
                        helper_covered_by_long, helper_saving_field, mostly_done, number, strong_signals, whole_percent)
from prerender import element_by_id

DEFAULT_TEMPLATE = os.path.join(os.path.dirname(HERE), "report-template.html")

REPORT_FONTS = ("Inter", "Manrope", "JetBrains Mono")
REQUIRED_IDS = ["overview", "side", "part-1", "part-2", "part-3", "trends", "limits", "report-issue"]
SECTION_ORDER = ["overview", "part-2", "part-3", "part-1"]
REQUIRED_TEXT = [
    "Recommendations based on your AI sessions",
    "Keep your skills current",
    "How your habits are changing",
    "Report an issue",
    "github.com/txz8096/second-look/issues/new",
]
# how sure, for patterns, recommendations and skill findings alike
CHIPS = {"Sure", "Likely", "Hunch"}
PILLS = {"High", "Medium", "Low"}
FORBIDDEN = {
    'class="skill-inventory"': "the skill lists were removed; the Skills page holds only what to fix or watch",
    "Personalize goals": "goals box was removed",
    'id="goal-': "goals box was removed",
    'id="more-charts"': "the More metrics dropdown was replaced by chart groups",
    "Change now": "slot labels were removed",
    'class="slot"': "slot labels were removed",
    "<dt>How sure</dt>": "the How sure row was removed from cards",
    "<dt>Why it matters</dt>": "the Why it matters group was removed from cards; the savings line states the impact",
    "Evidence and why it matters": "the evidence disclosure is labelled Evidence",
    ", paste: “": "give a prompt as an inline recommendation (section.try.try-inline), not a line to paste",
    '<span class="fix">Tell ': "give What you could automate next as an inline recommendation (section.try.try-inline)",
    "How we know this": "removed from cards",
    "How we'll know it worked": "removed from Try this blocks",
    'id="expand-all"': "Expand all / Collapse all was removed",
    'class="sample"': "no sample-data chips on real reports",
    "Part 1 of 3": "no part numbers",
    'class="last-list"': "recommendations from the last review now sit in .last-group cards",
    'id="glance"': "the at-a-glance table was removed; the numbers live in the charts",
    'id="start-here"': "the Start here line was removed; the headline says where to start",
    'id="toc"': "the floating contents menu was replaced by the sidebar",
    "Compare the fixes": "removed; each recommendation is its Try block",
    "review will check</span>": "the separate next-review fold was removed",
    'class="plan': "the plan was removed; each recommendation lives in its Try block",
    'class="diff"': "skill fixes are prompts they can paste into their AI app, not diffs",
    "Geist": "old font",
    '"Inter"': "old font",
}

# left over from the template's sample; the template itself is exempt
SAMPLE = {
    "Two of your longest sessions carried on into a second project": "Habits & usage still has template notes; replace HABIT_NOTES",
    "New projects like Atlas are where explaining up front": "Habits & usage still has template notes; replace HABIT_NOTES",
    "Checks drop off once new work looks finished": "Habits & usage still has template notes; replace HABIT_NOTES",
    "CUBE = sampleCube()": "the charts still use the template's sample data; replace sampleCube() with the collector's cube",
    "LIMITS = sampleLimits()": "the 5-hour limits still use the template's sample data; replace sampleLimits() with the collector's limits, or null",
    "Atlas redesign starts": "MILESTONES still holds the template's sample milestones; use the person's own, or []",
    "This is a sample report": "the sidebar note still says this is a sample report",
    "report-opt-sample": "the report menu still holds the template's sample dates; run report_menu.py, or on claude.ai use a plain label",
    "you’ve gotten better at explaining what you want": "the summary is still the template's sample text",
    "New work is where things go wrong": "the summary is still the template's sample text",
    "Rewrite this in my voice, no em dashes": "the automation list still holds the template's sample rows",
}
WEEK = re.compile(r"\d{4}-\d{2}-\d{2}$")
# the source ids the template's script can draw; any other id stops every chart
SOURCES = {"claude_ai", "claude_code", "codex", "cursor", "antigravity", "chatgpt", "gemini_web"}


# words that don't belong on the page; quotes from their sessions and code blocks are left out of this check
# a hyphen, dot or slash joins a word into a name (chat-summary, tokens.json), which belongs to them
LINT = [
    (r"(?<![\w./-])(crucial|robust|seamless|groundbreaking|transformative|vibrant|leverage|synergy|paramount|multifaceted|myriad|delve|tapestry)(?![\w/-]|\.\w)", "a banned word"),
    (r"\bnot just\b", "\"not just\" phrasing; state the point"),
    (r"\bthe coach\b", "say Second Look"),
    (r"(?<![\w./-])(?:chats?|conversations?)(?![\w/-]|\.\w)", "say session"),
    (r"(?<![\w./-])tokens?(?![\w/-]|\.\w)", "say usage, or describe the size"),
    (r"(?<![\w./-])cycles?(?![\w/-]|\.\w)", 'say "since your last review", or "last 4 weeks" for a 4-week number'),
    (r"(?<![\w./-])collector(?:[’']s)?(?![\w/-]|\.\w)", "say Second Look"),
    (r"\bmeasured usage\b", 'usage is an estimate; say "usage"'),
    (r"\ballowance\b", 'say "usage", or "5-hour limit" for the limit'),
    (r"\bfive-hour\b", 'write "5-hour limit"'),
    (r"\busage limits?\b", 'say "5-hour limit", or "weekly limit"'),
    (r"\b(?:pause[sd]?|stop(?:s|ped)?) you\b|\bcuts? you off\b", 'say which limit filled, in which app: "your Claude Code 5-hour limit filled"'),
    (r"\b(?:window|metered) usage\b", 'say whose usage over which period, such as "of your Claude Code usage since Jul 19"'),
    (r"\blog lines?\b", "say what happened in the reader's words"),
    (r"\d+\.\d+\s?%", 'round a percentage to a whole number, with "about" when it is an estimate'),
    (r"\b(?:she|he|her|hers|herself|him|himself|his)\b", 'a gendered pronoun; the report says "you", and the profile names the thing itself, unless the person stated their pronouns'),
    (r"\brather than\b", "contrast phrasing; state the point"),
]
# "X, not Y" sets up a contrast; the report states the point. Rule names in a card's rule table are the reader's own words
CONTRAST = re.compile(r"[^.!?¶]{0,40}, not\b[^.!?¶]{0,30}")
RULE_TABLES = re.compile(r'<details class="nested ic-rule-comparison">.*?</details>', re.S)
MONTHS = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?"
# when the evidence happened: a date, or one of the report's named windows
WINDOW = re.compile(MONTHS + r" \d{1,2}\b|\blast 4 weeks\b|\b4 weeks before\b|\bsince your last (?:review|report)\b", re.I)
# a savings line says what they get back; a task belongs in the panel's h4 or its prompt
# A claude.ai chat can't save a skill, write to Instructions or fetch from GitHub.
CLAUDE_AI_CANT = re.compile(r"before you save|wait for my yes before you (?:save|delete)|update my skill|write to my instructions|pull from GitHub|save this as a preference", re.I)
SAVES_TASK = re.compile(r"\s*(?:compare|check|track|measure|run|try|start|write|ask|review|test|note|watch|see|use|add|open)\b", re.I)
# "Open in <app>" starts a new session, so a prompt can't lean on one already under way
PROMPT_MIDWAY = re.compile(r"\bat the next\b|\b(?:in|during|for the rest of|earlier in|later in) (?:this|the current|our) (?:session|conversation|chat)\b|\bas (?:we )?discussed\b", re.I)
DATE = re.compile(r"\b(" + MONTHS + r") (\d{1,2})(?:\s?[–-]\s?(\d{1,2})\b)?", re.I)
NUMBER_WORDS = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
                "sixteen seventeen eighteen nineteen twenty").split()
# an evidence count is the exact number read; a hedge beside a list reads as a miscount
HEDGED_COUNT = re.compile(r"\b(?:at least|more than|over|up to|around|roughly) (?:\d+|" + "|".join(NUMBER_WORDS) + r") (?:[a-z-]+ ){0,2}sessions?\b", re.I)
SESSION_COUNT = re.compile(r"\b(\d[\d,]*) (?:[a-z-]+ ){0,2}sessions?\b", re.I)
NO_TESTS = re.compile(r"\b(?:no|without|missing) (?:tests?|evals?)\b", re.I)


QUOTED = re.compile(r"“[^”]*”|‘[^’]*’|„[^“”]*[“”]|「[^」]*」|\"[^\"\n]*\"")
CONTRAST_QUOTED = re.compile(r"“[^”]*”|‘[^’]*’|\"[^\"\n]*\"")


def lint_words(text):
    """(word, why) for each word that doesn't belong in plain page text; quoted words are theirs."""
    text = QUOTED.sub(" ", text)
    return [(word, why) for pattern, why in LINT
            for word in sorted({m.group(0) for m in re.finditer(pattern, text, re.I)})]


def lint_problems(html):
    text = re.sub(r"<(style|script|svg|pre|blockquote|code|title|q)\b.*?</\1>", " ", html, flags=re.S | re.I)
    text = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    text = htmllib.unescape(re.sub(r"<[^>]+>", " ", text))
    return [f'found "{word}" in the page text: {why}. If it is a name or their own words, keep it: put a name in <code> and their words in curly quotes'
            for word, why in lint_words(text)]


def contrast_phrases(text):
    """Each ", not" contrast in plain page text; quoted words are theirs."""
    return [m.group(0).strip(" ¶") for m in CONTRAST.finditer(CONTRAST_QUOTED.sub(" ", text))]


def contrast_problems(html):
    """The report states its point; it doesn't set one thing against another with ", not"."""
    text = RULE_TABLES.sub(" ", html)
    text = re.sub(r"<(style|script|svg|pre|blockquote|code|title|q)\b.*?</\1>", " ", text, flags=re.S | re.I)
    text = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    text = re.sub(r"</(?:p|div|li|td|th|h\d|summary|dt|dd|span)>", " ¶ ", text)
    return [f'"{phrase}" sets up a contrast with ", not"; state the point in one plain sentence'
            for phrase in contrast_phrases(plain(text))]


PROMPT_MAX = 1800  # an app link holds about this much


def prompt_problems(prompt, app_name):
    """What keeps a recommendation's prompt from working, given as the text the reader copies."""
    problems = []
    if len(prompt) > PROMPT_MAX:
        problems.append(f"the prompt is {len(prompt):,} characters; keep it under {PROMPT_MAX:,} so it fits in the app link")
    said = " ".join(prompt.split())
    ask = CLAUDE_AI_CANT.search(said) if app_name == "claude.ai" else None
    if ask:
        problems.append(f'a claude.ai chat can\'t do this ("{ask[0]}"); ask for the full corrected text and say "Don\'t try to save it.", or give the text to paste and the setting it goes in')
    midway = PROMPT_MIDWAY.search(said)
    if midway:
        problems.append(f'the prompt reads as if a session is under way ("{midway[0]}"); the button opens a new session, so say what to do from a fresh start')
    return problems


def saves_problems(said):
    """A savings line says what the reader gets back; a task belongs in the action or the prompt."""
    if SAVES_TASK.match(said):
        return ["reads as a task; say what the recommendation saves, in words when there is no count"]
    return []


def dates_in(text):
    """Every day a text names, with a range such as "Oct 14–15" counted day by day."""
    days = set()
    for month, first, last in DATE.findall(text):
        for day in range(int(first), max(int(first), int(last or first)) + 1):
            days.add((month[:3].lower(), day))
    return days


def plain(markup):
    return re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", markup))).strip()


def wording_problems(html):
    """One number is measured or estimated, never both, and a missing test isn't a finding on every row."""
    text = re.sub(r"<(style|script|svg|pre|blockquote|code|title|q)\b.*?</\1>", " ", html, flags=re.S | re.I)
    text = re.sub(r"</(?:p|div|li|td|th|h\d|summary|dt|dd|span class=\"saves-how\")>", " ¶ ", text)
    text = plain(text)
    problems = []
    for sentence in re.split(r"[.!?](?:\s|$)|¶", text):
        if re.search(r"\bmeasured\b", sentence, re.I) and re.search(r"\bestimate[sd]?\b", sentence, re.I):
            problems.append(f'"{sentence.strip()[:90]}" says both measured and estimated; pick the one that is true for that number and keep it')
    found = len(NO_TESTS.findall(text))
    if found > 1:
        problems.append(f"missing tests are noted {found} times; a skill without tests isn't a finding, so say it at most once, in one Worth a look row")
    return problems


# a project name reworded into something else reads as a kind of work or another name;
# a phrase with these after it is about the project's sessions
PROJECT_NOUN = r"\s+(?:sessions?|work|project)\b"


def recorded_projects(run):
    """The project names in one collect.py run, as it wrote them."""
    projects = run.get("projects") if isinstance(run, dict) else None
    if not isinstance(projects, dict):
        return set()
    return {n for n in projects.values() if isinstance(n, str) and n.strip() and n.lower() != "unknown"}


def project_names(paths):
    """The project names in collect.py's saved runs."""
    names = set()
    for path in paths:
        try:
            with open(path, encoding="utf-8") as f:
                names |= recorded_projects(json.load(f))
        except (OSError, ValueError, UnicodeError):
            continue
    return sorted(names)


def project_name_problems(html, names):
    """A project keeps the name Second Look gives it. "general Claude work" for claude-general, or
    "Second Look sessions" for second-look, reads as a kind of work or as sessions Second Look ran."""
    text = re.sub(r"<(style|script|svg|pre|blockquote|code|title|q)\b.*?</\1>", " ", html, flags=re.S | re.I)
    text = plain(re.sub(r"<!--.*?-->", " ", text, flags=re.S))
    text = re.sub(r"“[^”]*”|‘[^’]*’|\"[^\"\n]*\"", " ", text)
    problems = []
    for name in names:
        words = [w for w in re.split(r"[\s_-]+", name) if w]
        if not 2 <= len(words) <= 3:
            continue
        orders = {tuple(o) for o in itertools.permutations(words)}
        for order in orders:
            phrase = r"(?<![\w-])" + r"[\s_-]+".join(map(re.escape, order)) + r"(?![\w-])"
            for m in re.finditer(phrase + PROJECT_NOUN, text, re.I):
                said = re.match(phrase, m.group(0), re.I).group(0)
                if said.lower() != name.lower():
                    problems.append(f'"{m.group(0)}" rewords the {name} project; write its name as Second Look gives it, in plain text, and call it a project')
    return sorted(set(problems))


def card_text_problems(summary, evidence):
    """(where, message) for a pattern card's summary and Evidence fold, each as plain text; where is
    "summary" or "evidence". The evidence is placed in time, a date in the summary is one the evidence
    gives, and a count is the exact number read."""
    problems = []
    if not re.search(r"\d", evidence) or not WINDOW.search(evidence):
        problems.append(("evidence", 'the Evidence fold needs a count and when it happened (a date, "last 4 weeks", "since your last review" or "since your last report")'))
    missing = sorted(dates_in(summary) - dates_in(evidence))
    if missing:
        where = ", ".join(f"{m.capitalize()} {d}" for m, d in missing)
        problems.append(("summary", f"the summary gives {where}, which the Evidence fold doesn't; one session has one date everywhere, taken from its own record"))
    hedged = {}
    for field, text in (("evidence", evidence), ("summary", summary)):
        for m in HEDGED_COUNT.finditer(text):
            hedged[m.group(0)] = field
    for hedge in sorted(hedged):
        problems.append((hedged[hedge], f'"{hedge}" hedges a count; give the exact number of sessions read'))
    for sentence in re.split(r"(?<=[a-z0-9)”])[.!?](?:\s|$)", evidence):
        counts = [int(n.replace(",", "")) for n in SESSION_COUNT.findall(sentence)]
        listed = len(DATE.findall(sentence))
        if counts and listed >= 2 and listed > max(counts):
            problems.append(("evidence", f"the evidence says {max(counts)} sessions and lists {listed} dates; the count matches the list, or the list says it gives examples"))
    return problems


def card_problems(html):
    """Each pattern card's evidence is placed in time, and its button opens an app the evidence names."""
    problems = []
    for card in re.findall(r"<article\b[^>]*class=\"icard[^\"]*\"[^>]*>.*?</article>", html, re.S):
        cid = (re.search(r'id="([^"]+)"', card) or [None, "a pattern card"])[1]
        evidence = plain(" ".join(re.findall(r'<div class="ic-ev">(.*?)</div>', card, re.S)))
        summary = plain(" ".join(re.findall(r'<p class="ic-summary">(.*?)</p>', card, re.S)))
        problems += [f"{cid}: {message}" for _, message in card_text_problems(summary, evidence)]
        tags = re.search(r'<p class="ic-tags">(.*?)</p>', card, re.S)
        panel = re.search(r'<section class="try[^"]*"[^>]*data-app="(?:codex|claude-desktop)"[^>]*data-app-name="([^"]+)"', card)
        if tags and panel and htmllib.unescape(panel[1]) not in plain(tags[1]):
            problems.append(f"{cid}: the button opens {panel[1]}, which isn't among the apps the card names; open the app that holds most of the card's evidence")
    return problems


# "One comparison: since the last report" in SKILL.md: a card says a habit differs only from the collector's
# since_last_report block, which fill_report.py writes into the page as SINCE
SINCE_ANCHOR = re.compile(r"\bsince your last (?:report|review)\b|\bsince " + MONTHS + r" \d{1,2}\b", re.I)
# the other side of a comparison: "down from 37%", "37% before", "than before", "before" closing a clause, or a verb of change
SINCE_OTHER_SIDE = re.compile(r"\b(?:down|up) from\b|\d%? before\b|\bthan before\b|\bbefore\s*(?:$|[,;:)—–])|"
                              r"\b(?:rose|fell|dropped|climbed|doubled|halved|increased|decreased)\b|\bwent (?:up|down)\b", re.I)
# a change with its earlier number, wherever the sentence places it in time
CHANGE_FROM = re.compile(r"\b(?:down|up) from (?:about |around |roughly )?\d", re.I)
SINCE_WHY = {"first_review": "this is a first review, so there is no last report",
             "too_soon": "fewer than 7 days have passed since the last report",
             "few_since": "fewer than 10 sessions came after the last report",
             "few_before": "fewer than 10 sessions came before the last report",
             "unavailable": "this review has no collector run to compare from"}
# words a card uses for each habit in SINCE.metrics, kept apart so one phrase names one habit
HABIT_WORDS = {
    "briefed": r"\bbrief(?:ed|s)?\b", "corrections": r"\bcorrect(?:ed|ions?)\b",
    "checked": r"\basked for (?:a|the) check\b|\boutput checking\b|\basked for (?:sources|a critique)\b",
    "restarts": r"\brestart(?:s|ed)?\b|\bstarted over\b", "sessions": r"\bsessions (?:a|per) week\b",
    "skilled": r"\bskill use\b|\bran (?:a|one of your) skills?\b", "retyped": r"\bretyped\b|\btyped (?:a rule|rules)\b",
    "longshare": r"\blong[- ]sessions?\b|\bvery long sessions\b", "starttokens": r"\bloaded before you type\b|\bbefore your first message\b",
    "agentchecked": r"\btested by the AI\b|\bthe AI tested\b", "uncheckedships": r"\buntested (?:ships?|code)\b|\bhadn[’']t tested\b",
    "readheavy": r"\bread[- ]heavy\b", "repeats": r"\brepeat(?:s|ed)? requests?\b", "unattended": r"\bunattended\b",
    "setups": r"\bset[- ]?ups?\b", "parallel": r"\bparallel\b", "refinements": r"\brefinements?\b|\bfollow-up asks?\b",
}


def since_block(html):
    """SINCE as fill_report.py wrote it; a page without one has nothing to compare from."""
    m = re.search(r"const SINCE = (\{.*\});\n", html)
    try:
        block = json.loads(m.group(1)) if m else None
    except ValueError:
        block = None
    return block if isinstance(block, dict) else {"status": "unavailable"}


def since_claims(card):
    """The sentences of one card's own text that say a habit differs since the last report. The prompt
    and quoted words aren't the card speaking."""
    card = re.sub(r"<(pre|blockquote|q|code)\b.*?</\1>", " ", card, flags=re.S | re.I)
    text = plain(re.sub(r"</?(?:p|div|li|td|th|h\d|summary|dt|dd|section|details)\b[^>]*>", " ¶ ", card))
    claims = []
    for sentence in re.split(r"(?<=[.!?])\s+|¶", text):
        sentence = sentence.strip()
        if CHANGE_FROM.search(sentence) or (SINCE_ANCHOR.search(sentence) and SINCE_OTHER_SIDE.search(sentence)):
            claims.append(sentence)
    return claims


def since_problems(html):
    """A card compares since the last report only when the collector did: SINCE.status is "ok" and the habit's
    row has can_compare. Otherwise the Habits page shows no such comparison and the card would stand alone."""
    since = since_block(html)
    status, metrics = since.get("status"), since.get("metrics") if isinstance(since.get("metrics"), dict) else {}
    markup = re.sub(r"<script\b[^>]*>.*?</script>", "", html, flags=re.I | re.S)
    problems = []
    for card in re.findall(r"<article\b[^>]*class=\"icard[^\"]*\"[^>]*>.*?</article>", markup, re.S):
        cid = (re.search(r'id="([^"]+)"', card) or [None, "a pattern card"])[1]
        for claim in since_claims(card):
            said = claim if len(claim) <= 110 else claim[:107] + "…"
            if status != "ok":
                why = SINCE_WHY.get(status, "the collector made no comparison")
                problems.append(f'{cid}: "{said}" compares since the last report, but {why}; say nothing about what changed and describe the habit as it stands')
                continue
            thin = sorted(h for h, words in HABIT_WORDS.items() if re.search(words, claim, re.I)
                          and isinstance(metrics.get(h), dict) and not metrics[h].get("can_compare"))
            if thin:
                problems.append(f'{cid}: "{said}" compares since the last report, but since_last_report can\'t compare {", ".join(thin)} '
                                "(under 10 sessions on a side); say nothing about what changed and describe the habit as it stands")
    return problems


def to_date(s):
    try:
        return dt.date.fromisoformat(s)
    except ValueError:
        return None


def cube_problems(cube, end):
    """The data has to reach the report's END, and every id has to be one the script knows."""
    problems = []
    unknown = sorted({str(r["source"]) for r in cube if str(r["source"]) not in SOURCES})
    if unknown:
        problems.append(f"CUBE has sources the script can't draw: {', '.join(unknown)}")
    keys = [(r["week"], r["source"], r["category"], str(r.get("project") or "")) for r in cube]
    repeated = len(keys) - len(set(keys))
    if repeated:
        problems.append(f"CUBE repeats {repeated} rows for the same week, app, kind of work and project, which double-counts them; a week and app in the cube replaces the same one in history.json")
    for row in cube:
        project = row.get("project", "")
        if not isinstance(project, str) or "/" in project or "\\" in project or project in (".", ".."):
            problems.append("CUBE project must be a project ID/name or an empty string, never a path")
        if "project_label" in row and (not isinstance(row["project_label"], str) or any(c in row["project_label"] for c in "/\\")):
            problems.append("CUBE project_label must be a display name, never a path")
        if "days" not in row:
            continue
        days = row["days"]
        week = to_date(row["week"])
        if not isinstance(days, list) or not week:
            problems.append("CUBE daily totals must be a list within a valid week")
            continue
        dates = [to_date(str(day.get("date", ""))) if isinstance(day, dict) else None for day in days]
        if any(day is None or not week <= day <= week + dt.timedelta(days=6) for day in dates) or len(dates) != len(set(dates)):
            problems.append("CUBE daily dates must be unique and fall within their parent week")
            continue
        for key, value in row.items():
            if not isinstance(value, (int, float)):
                continue
            values = [day.get(key, 0) for day in days]
            if any(not isinstance(v, (int, float)) or v < 0 for v in values) or abs(sum(values) - value) > 1e-6:
                problems.append(f"CUBE daily {key} totals do not match their weekly total")
    if not end:
        return problems
    end -= dt.timedelta(days=end.weekday())
    days = [to_date(r["week"]) for r in cube if (r.get("sessions") or 0) > 0]
    days = [d for d in days if d]
    if days and not any(d <= end for d in days):
        problems.append(f"no CUBE row with sessions falls on or before END ({end})")
    elif days and max(days) > end + dt.timedelta(days=7):
        problems.append(f"END ({end}) is stale: the CUBE runs to {max(days)}, so its newest weeks would be dropped; END is the Monday of the last complete week")
    # the week in progress reads as a quiet full week. A new user with nothing earlier has only that week to show
    today = dt.date.today()
    if end >= today - dt.timedelta(days=today.weekday()) and any(d < end for d in days):
        problems.append(f"END ({end}) is the week in progress or later, so a part week would read as a quiet full week; END is the Monday of the last complete week")
    return problems


# id, what the report calls it, the count, what it's divided by
APP_MEASURES = (("restarts", "restarted sessions", "restarts", "sessions"),
                ("briefed", "briefed starts", "briefed", "briefable"),
                ("checked", "output checking", "checked", "build"),
                ("corrections", "corrections per message", "corrections", "prompts"))
APP_GAP_MIN = 30      # sessions (or messages) an app and the rest each need before their rates are compared
APP_GAP_POINTS = 15   # percentage points apart
APP_GAP_TIMES = 3     # and this many times the lower rate. Chosen lines: they flag Codex's reviewer sessions (41% beside 1%)


def app_gaps(cube):
    """Habits where one app's rate is far from the other apps' combined, at most one app per habit. People work
    much the same way across apps, so a wide gap usually means a reader counted something the user didn't do."""
    totals = {}
    for row in cube:
        app = totals.setdefault(row["source"], {})
        for _, _, num, den in APP_MEASURES:
            for key in (num, den):
                value = row.get(key, 0)
                app[key] = app.get(key, 0) + (value if isinstance(value, (int, float)) else 0)
    gaps = []
    for measure, words, num, den in APP_MEASURES:
        able = {a: t for a, t in totals.items() if t[den] >= APP_GAP_MIN}
        found = []
        for app, t in able.items():
            rest_n = sum(o[num] for a, o in able.items() if a != app)
            rest_d = sum(o[den] for a, o in able.items() if a != app)
            if rest_d < APP_GAP_MIN:
                continue
            rate, rest = t[num] / t[den], rest_n / rest_d
            low, high = sorted((rate, rest))
            if (high - low) * 100 >= APP_GAP_POINTS and high >= APP_GAP_TIMES * max(low, 0.01):
                found.append({"app": app, "measure": measure, "words": words, "rate": rate, "of": t[den], "rest": rest, "rest_of": rest_d})
        # one app that's off drags the others' combined rate with it, so name only the app furthest from the rest
        gaps += sorted(found, key=lambda g: (-abs(g["rate"] - g["rest"]), -g["rate"]))[:1]
    return gaps


def app_gap_problems(cube, reviewed=()):
    return [f"{APP_NAMES.get(g['app'], g['app'])} {g['words']}: {g['rate']:.0%} of {g['of']}, beside {g['rest']:.0%} of {g['rest_of']} in the other apps. "
            f"A gap this wide usually means the collector counted sessions or messages you didn't write. Read ten of that app's "
            f"sessions in the collector's output; if the difference is real, rerun with --app-gap-reviewed {g['app']}:{g['measure']}"
            for g in app_gaps(cube) if f"{g['app']}:{g['measure']}" not in reviewed]


def scope_of(html):
    """The report's SCOPE object, or {} when it isn't plain JSON."""
    m = re.search(r"const SCOPE = ", html)
    try:
        scope = json.JSONDecoder().raw_decode(html, m.end())[0] if m else {}
    except ValueError:
        return {}
    return scope if isinstance(scope, dict) else {}


def scope_sources(html):
    sources = scope_of(html).get("sources")
    return [s for s in sources if isinstance(s, dict)] if isinstance(sources, list) else []


def cut_problems(cube, scope):
    """A cut is the first day the data has for an app, so the charts hold nothing from before it."""
    problems = []
    sources = scope.get("sources")
    for source in sources if isinstance(sources, list) else []:
        cut = to_date(str(source.get("cut", ""))) if isinstance(source, dict) else None
        if not cut:
            continue
        weeks = [to_date(r["week"]) for r in cube if r["source"] == source.get("id") and (r.get("sessions") or 0) > 0]
        early = sorted(w for w in weeks if w and w + dt.timedelta(days=6) < cut)
        if early:
            app = APP_NAMES.get(source.get("id"), source.get("id"))
            problems.append(f"SCOPE says {app}'s sessions start on {cut}, but CUBE has {app} sessions in the week of {early[0]}; "
                            "a cut is the first day the data has for that app, so set it to that day or leave out the weeks before it")
    return problems


def limit_problems(html, end):
    """LIMITS is the collector's own output, for the same week as END, and its links go to cards on the page."""
    m = re.search(r"const LIMITS = ", html)
    if not m:
        return ["the trends script has no LIMITS; keep the template's data slot"]
    problems = []
    recs = re.search(r"const LIMIT_RECS = (\{.*?\});\n", html, re.S)
    try:
        links = json.loads(recs.group(1)) if recs else {}
        for app, rows in links.items():
            for card, covers in rows:
                if f'id="{card}"' not in html:
                    problems.append(f'LIMIT_RECS links {app} to "{card}", which is not a card in this report')
    except (ValueError, AttributeError, TypeError):
        problems.append('LIMIT_RECS must read {"claude_code": [["card-id", "what it covers"]], "codex": []}')
    if html[m.end():].startswith(("null", "sampleLimits()")):
        return problems
    try:
        limits, _ = json.JSONDecoder().raw_decode(html, m.end())
    except ValueError:
        return problems + ["LIMITS isn't the collector's limits object, or null"]
    if not isinstance(limits, dict) or not isinstance(limits.get("apps"), list):
        return problems + ["LIMITS isn't the collector's limits object, or null"]
    if end and limits["apps"] and limits.get("from") != (end - dt.timedelta(days=end.weekday())).isoformat():
        problems.append(f"LIMITS covers the week of {limits.get('from')} but END is {end}; take both from the same collector run")
    for a in limits["apps"]:
        if not isinstance(a, dict) or a.get("id") not in ("claude_code", "codex"):
            problems.append(f"LIMITS has an app the script can't draw: {a.get('id') if isinstance(a, dict) else a}")
            continue
        if not all(isinstance(h, dict) and h.get("day") in range(7) and h.get("slot") in range(6) for h in a.get("hits") or []):
            problems.append(f"LIMITS {a['id']} hits need a day from 0 to 6 and a slot from 0 to 5")
        weekly = a.get("weekly")   # absent in reports written before the collector counted weekly hits
        if weekly is not None and not (isinstance(weekly, dict) and isinstance(weekly.get("since_review"), int)
                                       and isinstance(weekly.get("hits"), list)
                                       and all(isinstance(h, dict) and h.get("day") in range(7) and h.get("slot") in range(6) for h in weekly["hits"])):
            problems.append(f"LIMITS {a['id']} weekly needs hits (each a day from 0 to 6 and a slot from 0 to 5) and a since_review count")
        cells = a.get("cells")
        if cells is None:   # the week's logs are gone, so the script draws no map
            continue
        if not isinstance(cells, list) or len(cells) != 7 or any(not isinstance(row, list) or len(row) != 6 for row in cells):
            problems.append(f"LIMITS {a['id']} cells need 7 days of 6 times")
    return problems


def summary_problems(html):
    """Keep the summary in everyday language and leave metric values to the charts."""
    m = re.search(r'<p class="summary">(.*?)</p>', html, re.S)
    if not m:
        return []
    problems = []
    if 'class="term"' in m.group(1):
        problems.append("the summary has term cards; write it in everyday words and leave the terms to the cards and charts")
    text = htmllib.unescape(re.sub(r"<[^>]+>", " ", m.group(1)))
    if re.search(r"\d\s*(%|pts?\b|percent\b|per 10\b)|\bin (ten|10)\b", text):
        problems.append("the summary quotes a metric; say what happened in words and leave the numbers to the charts")
    if not m.group(1).lstrip().startswith("<strong>"):
        problems.append("the summary doesn't open with its takeaway in <strong>; start with one bold sentence")
    if len(re.findall(r"[.!?](?:\s|$)", text.strip())) > 5:
        problems.append("the summary runs past five sentences; keep it to five at most")
    return problems


def sentences(text):
    """A text's sentences of five words or more, lowercased, for spotting one written twice."""
    parts = (re.sub(r"[^\w\s’']", "", s).lower().split() for s in re.split(r"(?<=[.!?])\s+", text))
    return {" ".join(words) for words in parts if len(words) >= 5}


def headline_problems(html):
    """Each page's headline says its own thing; the Overview summary isn't pasted under another heading."""
    summary = re.search(r'<p class="summary">(.*?)</p>', html, re.S)
    if not summary:
        return []
    problems = []
    for pid, name in (("part-2", "Recommendations"), ("part-3", "Skills")):
        start = html.find(f'id="{pid}"')
        head = re.search(r'<p class="headline">(.*?)</p>', html[start:], re.S) if start != -1 else None
        end = re.search(r'<div[^>]*\bclass="(?:part )?page"', html[start:]) if start != -1 else None
        if not head or (end and end.start() < head.start()):
            continue
        shared = sorted(sentences(plain(head[1])) & sentences(plain(summary[1])))
        if shared:
            problems.append(f'the {name} headline repeats the Overview summary word for word ("{shared[0][:70]}"); '
                            "say it once, and give the headline what the summary leaves out")
    return problems


def menu_problems(html):
    """The app bar keeps the template's report menu slot, which report_menu.py fills."""
    slot = re.search(r"<!-- report-menu -->(.*?)<!-- /report-menu -->", html, re.S)
    if slot and re.match(r'\s*<(?:details class="report-menu" id="report-menu"|p class="report-pick")', slot[1]) and 'class="report-date"' in slot[1]:
        return []
    return ["the app bar's report menu is missing: keep the template's block between <!-- report-menu --> and <!-- /report-menu -->, "
            "with the review's date in .report-date. Locally report_menu.py fills it; on claude.ai it holds p.report-pick"]


CARRIED_PILL = "From your last review"


def carried_cards(html):
    """The ids of the cards marked as from the last review, in page order."""
    heads = re.findall(r'<article id="([^"]+)" class="icard\b[^"]*">\s*<div class="ic-head">(.*?)</div>', html, re.S)
    return [cid for cid, head in heads if CARRIED_PILL in head]


def carried_problems(html):
    """A recommendation from the last review to try more comes back as a card with the "From your last review"
    pill. Those cards follow every new card and come before the project retro card, and each one is the card
    its row under "Try more" links to, with the card's own number."""
    problems = []
    cards = re.findall(r'<article id="([^"]+)" class="icard\b[^"]*">\s*<div class="ic-head">(?:<span class="rank">(\d+)</span>)?(.*?)</div>', html, re.S)
    rank = {cid: n for cid, n, _ in cards}
    carried = carried_cards(html)
    order = [cid for cid, _, _ in cards if cid != "p-retro"]
    new_after = [cid for cid in order[order.index(carried[0]):] if cid not in carried] if carried else []
    if new_after:
        problems.append(f"{', '.join(new_after)} come{'s' if len(new_after) == 1 else ''} after {carried[0]}, which is from your last review; "
                        "new cards come first, then the ones from the last review, then p-retro")
    if "p-retro" in carried:
        problems.append("p-retro: the project retro card isn't followed up, so it never comes back from the last review")
    follow = re.search(r'<section id="last-cycle".*?</section>', html, re.S)
    groups = re.findall(r'<div class="last-group">\s*<h4>([^<]+)</h4>(.*?)\n    </div>', follow[0], re.S) if follow else []
    linked = {}
    for heading, rows in groups:
        for target, n in re.findall(r'<a href="#([^"]+)">See card (\d+)</a>', rows):
            if heading != "Try more":
                problems.append(f'"{heading}" links to card {n}; only a recommendation to try more comes back as a card')
            elif target not in rank:
                problems.append(f'"Try more" links to #{target}, which isn\'t a card in this report')
            elif target not in carried:
                problems.append(f'"Try more" links to {target}, which has no "{CARRIED_PILL}" pill')
            elif rank[target] != n:
                problems.append(f'"Try more" says "See card {n}" for {target}, which is card {rank[target]}')
            linked[target] = n
    for cid in carried:
        if cid not in linked:
            problems.append(f'{cid} is from your last review, but no row under "Try more" in "Following up on your last review" links to it')
    return problems


def review_log_problems(html):
    """The notes kept for the next claude.ai review sit folded in Settings: nothing to copy, no sidebar link."""
    problems = []
    side = re.search(r'<div class="side-about"[^>]*>(.*?)</aside>', html, re.S)
    if side and re.search(r'href="#review-log"|review log', side.group(1), re.I):
        problems.append("the sidebar links to the review notes; they are for the next review to read, so keep them in Settings with no link in the sidebar")
    m = re.search(r'<section[^>]*id="review-log"([^>]*)>(.*?)</section>', html, re.S)
    scope_m = re.search(r"const SCOPE = (\{.*?\});\n", html, re.S)
    on_claude_ai = bool(scope_m and '"not_readable"' in scope_m.group(1))
    if not m:
        if on_claude_ai:
            problems.append('a claude.ai report needs the template\'s #review-log section ("Notes for your next review") in Settings; it is where the next review reads the profile and the Log entry')
        return problems
    attrs, body = m.groups()
    if re.search(r'class="[^"]*\b(copy|field)\b', body):
        problems.append("the review notes have a Copy button or a prompt field; nobody pastes them anywhere, so keep the template's plain pre inside its fold")
    pre = re.search(r"<pre>(.*?)</pre>", body, re.S)
    filled = bool(pre and pre.group(1).strip())
    hidden = bool(re.search(r"\bhidden\b", attrs))
    if on_claude_ai and (hidden or not filled):
        problems.append("on claude.ai, remove hidden from #review-log and put the profile and this review's Log entry in its pre; the next review has nowhere else to read them")
    if not on_claude_ai and not hidden:
        problems.append("a local report keeps #review-log hidden; the profile and the Log are saved in ~/.second-look/")
    return problems


def script_problems(html, reviewed=()):
    """The trends data slot and, when node is installed, a syntax check of the inline script."""
    problems = []
    if not re.search(r'const END = "\d{4}-\d{2}-\d{2}";', html):
        problems.append('the trends script needs END = "YYYY-MM-DD", the Monday of the last complete week')
    end_m = re.search(r'const END = "(\d{4}-\d{2}-\d{2})";', html)
    end = to_date(end_m.group(1)) if end_m else None
    if end_m and not end:
        problems.append(f'END ("{end_m.group(1)}") isn\'t a real date')
    scope_m = re.search(r"const SCOPE = (\{.*?\});\n", html, re.S)
    if scope_m:
        try:
            ids = [str(s.get("id")) for s in json.loads(scope_m.group(1)).get("sources", [])]
        except (ValueError, AttributeError):
            ids = []  # not plain JSON; the syntax check below still runs
        unknown = sorted(set(ids) - SOURCES)
        if unknown:
            problems.append(f"SCOPE has sources the script can't draw: {', '.join(unknown)}")
    problems += limit_problems(html, end)
    at = html.find("const CUBE = ")
    if at == -1:
        problems.append("the trends script has no CUBE; keep the template's data slot")
    elif html[at + 13] == "[":
        try:
            cube, _ = json.JSONDecoder().raw_decode(html, at + 13)
        except ValueError:
            cube = None  # not plain JSON; the syntax check below still runs
        if cube is not None:
            bad = [r for r in cube if not (isinstance(r, dict) and WEEK.match(str(r.get("week", ""))) and r.get("source") and r.get("category"))]
            if bad:
                problems.append(f'{len(bad)} CUBE rows lack the collector\'s "week" (YYYY-MM-DD), "source" and "category"; paste the cube as collect.py writes it')
            elif cube:  # a claude.ai run with no export has no cube
                problems += cube_problems(cube, end) + app_gap_problems(cube, reviewed) + cut_problems(cube, scope_of(html))
            elif re.search(r'id="overview"[^>]*data-history="full"', html):
                problems.append('CUBE is empty while #overview is data-history="full", so the chart card and the Habits & usage page render empty; on claude.ai without an export set data-history="sampled" and fill the "What this review includes" card')
    node = shutil.which("node")
    scripts = re.findall(r"<script>(.*?)</script>", html, re.S)
    if node and scripts:
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False, encoding="utf-8") as f:
            f.write("\n".join(scripts))
        try:
            run = subprocess.run([node, "--check", f.name], capture_output=True, text=True, timeout=30)
        finally:
            os.unlink(f.name)
        if run.returncode != 0:
            err = next((l for l in run.stderr.splitlines() if "Error" in l), run.stderr.strip()[:200])
            problems.append(f"the inline script has a syntax error, so no charts will draw: {err}")
    return problems


def style_of(html):
    m = re.findall(r"<style>(.*?)</style>", html, re.S)
    return m


AREAS = ("briefing", "verification", "context", "corrections", "repeat_work", "usage", "delegation")
ROUTINES_CARD = "p-routines"   # the one card that holds every suggested routine
ROUTINES_MAX = 3               # examples: the session the card opens looks for more
ROUTINE_TIMES = 3               # a routine rests on requests from this many different days
# the prompt looks for more routines, lets the person sort them, and creates none before they say yes
ROUTINE_PROMISES = ("Look for more before we choose", "Don't create or change anything yet", "ask me to sort them", "Create it only after I say yes")
RETRO_AREA = "retro"   # the project retro card's candidate; not an evidence area, so the record's areas don't list it
# an evidence ID names one session: <source>:<id>. A date in the id's place names no session
DATED_ID = re.compile(r"^[a-z_]+:\d{4}-\d{2}-\d{2}$")
# the steps of "1. Skill freshness" in SKILL.md
SKILL_CHECKS = ("inventory", "fact_check", "release_scan", "health_check", "tests")

class PatternCards(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.ids = set()
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        if tag == "article":
            attrs = dict(attrs)
            if "icard" in (attrs.get("class") or "").split():
                self.ids.add(attrs.get("id") or "")


EVIDENCE_ID = re.compile(r"[a-z_]+:[0-9a-f]{8}")


def collector_evidence(paths):
    """The session IDs collect.py listed and the dates its review-window run read, from its saved output.
    An --all-history run adds IDs only for apps no review-window run read (a data export, for example), so a
    session from before the window in an app the window run did read stays uncitable. Those come back as older."""
    ids, windows, problems = set(), [], []
    runs = []   # (is the whole history, the IDs it lists, the apps it read)

    def walk(node):
        if isinstance(node, dict):
            node = list(node.values())
        if isinstance(node, list):
            for item in node:
                walk(item)
        elif isinstance(node, str) and EVIDENCE_ID.fullmatch(node):
            found.add(node)

    for path in paths:
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError, UnicodeError):
            problems.append(f"--evidence {path} is missing or isn't JSON; save the collector's output with collect.py --out")
            continue
        listed = data.get("session_ids") if isinstance(data, dict) else None
        dates = data.get("preflight") if isinstance(data, dict) else None
        if not isinstance(listed, dict) or not isinstance(dates, dict):
            problems.append(f"--evidence {path} has no session_ids or preflight; run this version's collect.py again with --out")
            continue
        found = set()
        for source, hashes in listed.items():
            found.update(f"{source}:{h}" for h in str(hashes).split())
        walk(data)
        scope = data.get("scope") if isinstance(data.get("scope"), dict) else {}
        read = {s.get("id") for s in scope.get("sources") or [] if isinstance(s, dict) and s.get("state") in ("logs", "export")}
        runs.append((bool(dates.get("all_history")), found, read | set(listed)))
        if not dates.get("all_history"):
            windows.append([dates.get("from"), dates.get("to")])
    in_window = set().union(*[apps for whole, _, apps in runs if not whole]) if windows else set()
    older = set()
    for whole, found, _ in runs:
        if whole:
            older |= {i for i in found if i.split(":")[0] in in_window}
            found = {i for i in found if i.split(":")[0] not in in_window}
        ids |= found
    return ids, windows, problems, older - ids


def typed_openers(paths):
    """{evidence ID: day} for every request the history run lists as typed by hand (routines.openers)."""
    out = {}
    for path in paths:
        try:
            with open(path, encoding="utf-8") as f:
                block = json.load(f).get("routines")
        except (OSError, ValueError, AttributeError):
            continue   # collector_evidence reports a file it can't read
        openers = block.get("openers") if isinstance(block, dict) else None
        for lines in openers.values() if isinstance(openers, dict) else []:
            out.update(line.split(" ", 2)[:2] for line in lines)
    return out


def routines_problems(html, record):
    """One card holds every suggested routine. Each routine's count is the number of requests it cites, and the card's
    prompt carries every routine with that count."""
    problems = []
    kept = [(i, c) for i, c in enumerate(record["candidates"], 1) if isinstance(c, dict) and c.get("decision") == "kept"]
    for i, c in kept:
        if "routines" in c and c.get("card") != ROUTINES_CARD:
            problems.append(f"kept candidate {i} lists routines, so its card is {ROUTINES_CARD}: every suggested routine goes on that one card")
    ours = [(i, c) for i, c in kept if c.get("card") == ROUTINES_CARD]
    if not ours:
        return problems
    if len(ours) > 1:
        return problems + [f"{ROUTINES_CARD} has {len(ours)} kept candidates; record one, with every suggested routine in its routines list"]
    i, c = ours[0]
    rows = c.get("routines")
    if not isinstance(rows, list) or not rows or not all(
            isinstance(r, dict) and nonblank(r.get("name")) and isinstance(r.get("evidence"), list)
            and r["evidence"] and all(map(nonblank, r["evidence"])) for r in rows):
        return problems + [f'kept candidate {i} needs routines: [{{"name": <its name in the prompt>, "evidence": [<ID of each request>]}}]']
    if len(rows) > ROUTINES_MAX:
        problems.append(f"{ROUTINES_CARD} suggests {len(rows)} routines; keep the {ROUTINES_MAX} with the most behind them")
    cited = [e for r in rows for e in r["evidence"]]
    for e in sorted({e for e in cited if cited.count(e) > 1}):
        problems.append(f"{ROUTINES_CARD}: {e} is counted more than once; a request counts toward one routine, once")
    if set(cited) != set(c["evidence"] if isinstance(c.get("evidence"), list) else []):
        problems.append(f"kept candidate {i}: its evidence is the IDs its routines cite, no more and no fewer")
    article = re.search(rf'<article\b[^>]*\bid="{ROUTINES_CARD}"[\s\S]*?</article>', html)
    prompt = re.search(r"<pre>([\s\S]*?)</pre>", article[0]) if article else None
    lines = htmllib.unescape(prompt[1]).splitlines() if prompt else []
    for r in rows:
        name, n = r["name"], len(r["evidence"])
        if article and not any(name in line and re.search(rf"\b{n} times?\b" if n > 1 else r"\b(?:once|1 time)\b", line) for line in lines):
            problems.append(f'{ROUTINES_CARD}: the prompt needs a line with "{name}" and how often they asked for it ({"once" if n == 1 else f"{n} times"})')
    summary = re.search(r'<p class="ic-summary">([\s\S]*?)</p>', article[0]) if article else None
    if article and not (summary and says_count(plain(summary[1]), len(rows))):
        problems.append(f"{ROUTINES_CARD}: the summary says how many routines the card suggests ({len(rows)})")
    action = re.search(r"<h4[^>]*>([\s\S]*?)</h4>", article[0]) if article else None
    wrong = [n for n in re.findall(r"\b(\d+) routines?\b", plain(action[1]) if action else "") if int(n) != len(rows)]
    if wrong:
        problems.append(f"{ROUTINES_CARD}: the action says {wrong[0]} routines, but the card suggests {len(rows)}")
    if article:
        said = " ".join("\n".join(lines).replace("\u2019", "'").split())
        problems += [f'{ROUTINES_CARD}: the prompt must say "{words}", since it looks for more routines and lets them choose before it creates any'
                     for words in ROUTINE_PROMISES if words not in said]
    return problems


def routine_run(paths):
    """The history run, the one with a routines block, or None when no run has one."""
    for path in paths:
        try:
            with open(path, encoding="utf-8") as f:
                run = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(run, dict) and isinstance(run.get("routines"), dict):
            return run
    return None


def routine_saving(requests, days):
    """Requests a month: per 30 days covered, a half rounded up. Under 30 days covered is never scaled up."""
    days = max(days, 30)
    return (requests * 60 + days) // (2 * days)


def routine_request_problems(html, record, paths):
    """The whole request list was read, each request a suggested routine cites is on it, there are enough of them to show
    a rhythm, and the saving follows from their number."""
    run = routine_run(paths)
    if run is None:
        return []
    block = run["routines"]
    typed, problems = typed_openers(paths), []
    marks = list(routines.marks(run).values())
    said = record.get("routines_read")
    if said != marks:
        right = len([m for m in said if m in marks]) if isinstance(said, list) else 0
        problems.append(f"routines_read has {right} of the {len(marks)} read marks in the list routines.py prints, or has them out of order. "
                        "Read every part from start to end, look for routines again, then record each READ MARK in order")
    for c in record["candidates"]:
        if not isinstance(c, dict) or c.get("decision") != "kept" or c.get("card") != ROUTINES_CARD:
            continue
        monthly = 0
        for r in c["routines"] if isinstance(c.get("routines"), list) else []:
            if not isinstance(r, dict) or not isinstance(r.get("evidence"), list):
                continue   # routines_problems reports the shape
            cited = set(map(str, r["evidence"]))
            unknown = sorted(cited - typed.keys())
            if unknown:
                problems.append(f'{ROUTINES_CARD}: "{r.get("name")}" cites {", ".join(unknown)}, which routines.openers doesn\'t list as typed by hand')
                continue
            days = {typed[e] for e in cited}
            if len(days) < len(cited):
                problems.append(f'{ROUTINES_CARD}: "{r.get("name")}" cites more than one request from the same day; a day counts once')
            if r.get("names_period") is True:
                continue   # one request shows no rhythm to count a saving from
            monthly += len(cited)
            if len(days) < ROUTINE_TIMES:
                problems.append(f'{ROUTINES_CARD}: "{r.get("name")}" rests on requests from {len(days)} day{"s" if len(days) != 1 else ""}; a routine needs '
                                f"{ROUTINE_TIMES}, or names_period when the request itself names a repeating period")
        article = re.search(rf'<article\b[^>]*\bid="{ROUTINES_CARD}"[\s\S]*?</article>', html)
        saves = re.search(r'<p class="try-saves">([\s\S]*?)(?:<span class="term-card"|</p>)', article[0]) if article else None
        if monthly and saves and isinstance(block.get("days"), int):
            due = routine_saving(monthly, block["days"])
            if not says_count(plain(saves[1]), due):
                problems.append(f"{ROUTINES_CARD}: the saving should say about {due} requests a month ({monthly} requests in {block['days']} days)")
    return problems


def evidence_problems(html, record, paths):
    """Cited session IDs exist in the collector's output, and review.window is the dates the collector read.
    This shows a session exists, never that it supports the claim."""
    ids, windows, problems, older = collector_evidence(paths)
    if problems:
        return problems
    for i, candidate in enumerate(record["candidates"], 1):
        evidence = candidate.get("evidence") if isinstance(candidate, dict) else None
        if not isinstance(evidence, list) or candidate.get("decision") != "kept":
            continue
        if candidate.get("from_last_review"):
            continue  # its pattern didn't show in this window, so it keeps the evidence the last review checked
        unknown = [e for e in evidence if isinstance(e, str) and EVIDENCE_ID.fullmatch(e) and e not in ids]
        early = [e for e in unknown if e in older]
        unknown = [e for e in unknown if e not in older]
        if candidate.get("card") == ROUTINES_CARD:
            early = []   # a rhythm needs 60 days to show; routines_problems holds each ID to the history run's list
        if early:
            problems.append(f"kept candidate {i} cites {len(early)} session{'s' if len(early) > 1 else ''} from before the review window: "
                            f"{', '.join(early)}. Dated evidence stays inside the window, so cite sessions the review-window run lists, or drop the candidate")
        if unknown:
            problems.append(f"kept candidate {i} cites {len(unknown)} session ID{'s' if len(unknown) > 1 else ''} the collector didn't list for this review: "
                            f"{', '.join(unknown)}. Copy IDs from the collector's output (its samples or session_ids), or drop the candidate")
    window = record["review"].get("window")
    if not windows:
        problems.append("--evidence has only an --all-history run; add the review-window run (collect.py --days N --out <file>) "
                        "so review.window can be checked")
    elif window not in windows:
        read = " or ".join(f"{a} to {b}" for a, b in windows)
        problems.append(f"review.window is {json.dumps(window)}, but the collector read {read}. Use the collector's dates "
                        "(preflight.from and preflight.to) in the record and in the report's coverage line")
    return problems + routine_request_problems(html, record, paths) + signal_problems(record, paths) + selection_problems(html, record, paths) \
        + card_app_problems(html, record, paths) + retro_app_problems(html, record, paths)


def selection_problems(html, record, paths):
    """The record follows select_cards.py's rows, worked out again from the same two runs."""
    window_run, history = select_cards.runs_of(paths)
    if window_run is None or history is None:
        return []
    overview = re.search(r'<\w+\b[^>]*\bid="overview"[^>]*>', html)
    settled = set()
    for heading, group in re.findall(r'<div class="last-group">\s*<h4>(.*?)</h4>(.*?)</div>', html, re.S):
        if heading in ("Keep doing these", "You can stop these"):
            settled |= {plain(name) for name in re.findall(r'<span class="fix-name">(.*?)</span><span class="fix-result">', group, re.S)}
    checks = window_run.get("agent_checks") if isinstance(window_run.get("agent_checks"), dict) else {}
    edits = [checks.get("agent_checked"), checks.get("sessions_with_edits")]
    apps = {}
    for card, tags in CARD_APPS.findall(html):
        names = [name.strip().lower() for name in plain(re.sub(r"<span\b.*?</span>", "", tags, flags=re.S)).split(",")]
        apps[card] = {APP_IDS.get(name, name) for name in names if name}
    return select_cards.record_problems(record, select_cards.select(window_run, history), {
        "carried": carried_cards(html), "sparse": bool(overview and 'data-history="sparse"' in overview[0]),
        "settled": settled, "ids": collector_evidence(paths)[0], "apps": apps, "full_year": window_run.get("window_days") == 365,
        "edits_checked": edits if all(map(select_cards.number, edits)) else None})


CARD_APPS = re.compile(r'<article id="([^"]+)" class="icard\b[^"]*">.*?<p class="ic-tags">(.*?)</p>', re.S)
APP_IDS = {**{name.lower(): app for app, name in APP_NAMES.items()}, "claude.ai": "claude_ai"}


def retro_app_problems(html, record, paths):
    """The project retro card names the apps its project's sessions ran in, as retro.py's card_apps gives them, so
    every app writes the same ones. Worked out again from the all-history run, as of the day it was made, with
    retros.json as it was before this review marked its project. When a later review has marked a project since,
    that state is gone, so any project that passes the bar is accepted."""
    history_path = next((p for p in paths if "cube" in read_json(p)), None)
    tags = next((tags for card, tags in CARD_APPS.findall(html) if card == "p-retro"), None)
    if history_path is None or tags is None or (record.get("review") or {}).get("only"):
        return []
    history = read_json(history_path)
    today = retro.run_day(history)
    if today is None:
        return []
    state_file = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(history_path))), "retros.json")
    state, sure = retro.before_mark(read_json(state_file) if os.path.exists(state_file) else {}, today)
    listed = retro.pick(history["cube"], state if sure else {}, today, limit=None)["candidates"]
    allowed = [retro.card_apps(c) for c in (listed[:1] if sure else listed)]
    named = sorted(name.strip() for name in plain(re.sub(r"<span\b.*?</span>", "", tags, flags=re.S)).split(",") if name.strip())
    if not allowed or named in allowed:
        return []
    say = lambda apps: ", ".join(apps) or "no app"
    return [f"p-retro names {say(named)}, but the project retro.py lists first has sessions in {say(allowed[0])}. "
            "Name exactly the apps in card_apps from retro.py's output, spelled as it prints them"]


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def card_app_problems(html, record, paths):
    """A card names an app only when that app's sessions show the habit, by the all-history run's own counts.
    Habits and apps the run has no count for are left alone, and so is a card that keeps the last review's evidence."""
    totals, agent_checks = {}, {}
    for path in paths:
        with open(path, encoding="utf-8") as f:   # collector_evidence already read it as JSON with a preflight block
            data = json.load(f)
        if not data["preflight"].get("all_history"):
            agent_checks = data.get("agent_checks") or {}
            continue
        for row in data.get("cube") or []:
            app = totals.setdefault(row["source"], {})
            for key, value in row.items():
                if number(value):
                    app[key] = app.get(key, 0) + value
    if not totals:
        return []
    counts = {}
    for candidate in record["candidates"]:
        if isinstance(candidate, dict) and candidate.get("decision") == "kept":
            counts.setdefault(candidate.get("card"), []).append(
                None if candidate.get("from_last_review") else habit_count(candidate, agent_checks))
    problems = []
    for card, tags in CARD_APPS.findall(html):
        if not counts.get(card) or None in counts[card]:
            continue
        for name in plain(re.sub(r"<span\b.*?</span>", "", tags, flags=re.S)).split(","):
            name = name.strip()
            n = totals.get(APP_IDS.get(name.lower()))
            if not n:
                continue   # no session of this app in the run, so nothing counts it
            said = []
            for done, of, sessions, did in counts[card]:
                if app_shows_habit(n, done, of):
                    break
                total = n.get(of, 0)
                said.append(f"{n.get(done, 0)} of {total} {sessions.replace('session', 'sessions', 1) if total != 1 else sessions} {did}")
            else:
                problems.append(f"{card} names {name}, but its sessions don't show the habit: {' and '.join(said)}. "
                                f"Take {name} off the card's apps; a card names only the apps its evidence comes from")
    return problems


def first_review_problems(html, paths):
    """A first review that read only the most recent sessions says so: the coverage line gives the count the
    collector read and the older sessions it left, so nobody takes the report for the whole year."""
    for path in paths or []:
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError, UnicodeError):
            continue
        first = data.get("first_review") if isinstance(data, dict) else None
        if not (isinstance(first, dict) and first.get("staged") and isinstance(first.get("older"), dict)) or "cube" in data:
            continue
        line = re.search(r'<p class="[^"]*\breport-span\b[^"]*"[^>]*>(.*?)</p>', html, re.S)
        text = plain(line[1]) if line else ""
        want = f"This review reads your most recent {first['sessions_read']:,} sessions, from "
        older = f"About {first['older']['sessions']:,} older sessions from the past year weren’t read."
        if 'data-history="sparse"' not in html and not (text.startswith(want) and older in text):
            return [f'this first review read the most recent sessions only, so the coverage line starts "{want}<first day> to <review day>." '
                    f'and then says "{older}"; build the report with fill_report.py, which writes it from the collector\'s first_review block']
    return []


ASKS_FOR_RULE = re.compile(r"\b(?:add|set up|save|write)\b[^.]*\brules?\b", re.I)


def existing_rule_problems(html, i, card, existing):
    """A rule the user's instruction file already holds is never recommended again: the card says where it is
    and recommends another form (see "Check the rules they already have" in SKILL.md)."""
    if existing is None:
        return []
    if not (isinstance(existing, dict) and nonblank(existing.get("file")) and nonblank(existing.get("rule"))):
        return [f"kept candidate {i} needs existing_rule as {{\"file\": <instruction file>, \"rule\": <the line it holds>}}, or null"]
    article = re.search(rf'<article\b[^>]*\bid="{re.escape(card)}"[\s\S]*?</article>', html)
    if not article:
        return []
    article = article.group(0)
    problems = []
    name = existing["file"].rstrip("/").rsplit("/", 1)[-1]
    evidence = re.search(r'<div class="ic-ev">([\s\S]*?)</div>', article)
    if not evidence or name.lower() not in plain(evidence.group(1)).lower():
        problems.append(f"{card}: {existing['file']} already holds this rule (existing_rule), so the card's evidence "
                        f"names {name} and says the problem kept coming back with the rule in place")
    headline = re.search(r'<h4\b[^>]*>([\s\S]*?)</h4>', article)
    if headline and ASKS_FOR_RULE.search(plain(headline.group(1))):
        problems.append(f'{card}: "{plain(headline.group(1))}" asks for a rule {existing["file"]} already holds. '
                        "Recommend another form (sharpen that line, a hook, a setting or a habit), or drop the card")
    return problems


PRINCIPLE_KINDS = ("product", "design", "security")
PRINCIPLES_FILE = re.compile(r"\bprinciples?\b", re.I)
NO_FOLDER = ("claude_ai:", "chatgpt:", "gemini_web:")   # chats, which have no project folder to keep a file in
NOT_FOR_PRINCIPLES = ("security.md", "claude.md", "agents.md")   # a policy GitHub shows, and files that load in every session
PRINCIPLES_PROMISES = ("add to it and don't start a second", "add nothing I didn't say", "wait for my yes")
PRINCIPLES_NEW = "it doesn't load in every session"   # a new file's instruction line; a file they have is already pointed to


def words_of(text):
    """Text as the reader sees it, with one kind of quote mark and one space, so a quote can be found in a prompt."""
    return " ".join(re.sub("[\u201c\u201d]", '"', text.replace("\u2019", "'").replace("\u2018", "'")).split())


def principles_problems(html, record, paths=()):
    """A card that asks for a principles file rests on enough different corrections, from enough sessions, in one
    project, and its prompt carries each of them in the person's words (see "One principles file" in SKILL.md).
    This counts what the record lists. It can't tell whether two corrections really differ or share one idea."""
    problems, project_of, name_of = [], {}, {}
    for path in paths:
        try:
            with open(path, encoding="utf-8") as f:
                run = json.load(f)
            names = run.get("projects") or {}   # by_project gives the collector's ID for a project, and projects its name
            name_of.update(names)
            project_of.update({s["id"]: str(names.get(r["project"], r["project"])) for r in run["corrections"]["by_project"] for s in r["samples"]})
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue   # collector_evidence reports a file it can't read; a run with no corrections names no project
    # candidate_problems reports a kept candidate whose card isn't an ID
    kept = [(i, c) for i, c in enumerate(record["candidates"], 1) if isinstance(c, dict) and c.get("decision") == "kept" and nonblank(c.get("card"))]
    files = collections.Counter()
    # a file that already says it is sharpened, not drafted, so that card has existing_rule in place of a list
    listed = {c.get("card") for _, c in kept if c.get("principles") is not None or isinstance(c.get("existing_rule"), dict)}
    for article in re.finditer(r'<article\b[^>]*\bid="([^"]+)"[\s\S]*?</article>', html):
        action = re.search(r"<h4\b[^>]*>([\s\S]*?)</h4>", article[0])
        if action and PRINCIPLES_FILE.search(plain(action[1])) and article[1] not in listed:
            problems.append(f"{article[1]} asks for a principles file, so its candidate needs principles: the corrections behind it")
    for i, c in kept:
        group = c.get("principles")
        if group is None:
            continue
        rows = group.get("corrections") if isinstance(group, dict) else None
        if not (isinstance(group, dict) and all(nonblank(group.get(k)) for k in ("project", "principle", "file"))
                and group.get("kind") in PRINCIPLE_KINDS and isinstance(rows, list) and rows and all(
                    isinstance(r, dict) and nonblank(r.get("what")) and nonblank(r.get("quote")) and isinstance(r.get("evidence"), list)
                    and r["evidence"] and all(map(nonblank, r["evidence"])) for r in rows)):
            problems.append(f'kept candidate {i} needs principles as {{"project", "kind": product | design | security, "principle", "file", '
                            '"corrections": [{"what", "quote", "evidence": [<session ID>]}]}')
            continue
        card = c.get("card")
        if c.get("area") != "corrections":
            problems.append(f"kept candidate {i} lists principles, so its area is corrections")
        different = {words_of(r["what"]).lower() for r in rows}
        if len(different) < len(rows) or len({words_of(r["quote"]).lower() for r in rows}) < len(rows):
            problems.append(f"{card}: the same correction is listed twice; one that came back counts once, with every session in its evidence")
        project = str(name_of.get(group["project"], group["project"]))   # the record may give the collector's ID for it
        name = group["file"].rsplit("/", 1)[-1].lower()
        if name in NOT_FOR_PRINCIPLES:
            problems.append(f"{card}: principles don't go in {group['file']}; use a file of their own, such as docs/DESIGN.md")
        files[project.lower(), group["file"].lower()] += 1
        if files[project.lower(), group["file"].lower()] == 2:
            problems.append(f"{card}: another card already asks for {group['file']} in {project}; one file gets one card")
        cited = {e for r in rows for e in r["evidence"]}
        if len(different) < PRINCIPLES_MIN or len(cited) < PRINCIPLES_SESSIONS_MIN:
            problems.append(f"{card}: {len(different)} different correction{'s' if len(different) != 1 else ''} across {len(cited)} session{'s' if len(cited) != 1 else ''}; a principles file needs at least "
                            f"{PRINCIPLES_MIN} across {PRINCIPLES_SESSIONS_MIN}. Judge each one on its own as a rule, or drop it")
        if sorted(cited) != sorted({str(e) for e in c["evidence"]} if isinstance(c.get("evidence"), list) else []):
            problems.append(f"kept candidate {i}: its evidence is the IDs its corrections cite, no more and no fewer")
        elsewhere = sorted(e for e in cited if project_of.get(e, project).lower() != project.lower())
        if elsewhere:
            problems.append(f"{card}: {', '.join(f'{e} is from {project_of[e]}' for e in elsewhere)}; "
                            f"a principles file holds corrections from one project ({project})")
        if any(e.startswith(NO_FOLDER) for e in cited):
            problems.append(f"{card}: a claude.ai, ChatGPT or Gemini chat has no project folder to keep a principles file in; leave its sessions out")
        article = re.search(rf'<article\b[^>]*\bid="{re.escape(str(card))}"[\s\S]*?</article>', html)
        prompt = re.search(r"<pre>([\s\S]*?)</pre>", article[0]) if article else None
        if not article:
            continue   # candidate_problems reports a candidate with no card
        said = words_of(htmllib.unescape(prompt[1])) if prompt else ""
        if group["project"] != project and group["project"] in article[0]:
            problems.append(f"{card}: write the project's name, {project}, where the card says {group['project']}")
        for r in rows:
            if words_of(r["quote"]).lower() not in said.lower():
                problems.append(f'{card}: the prompt needs this correction in their words: "{r["quote"]}"')
        promises = (group["file"],) + PRINCIPLES_PROMISES + (() if said.startswith("Add to") else (PRINCIPLES_NEW,))
        problems += [f'{card}: the prompt must say "{words}"' for words in promises if words.lower() not in said.lower()]
    return problems


def merged_card_problems(kept):
    """Two kept candidates share a card only when they rest on some of the same evidence."""
    problems = []
    for card, group in sorted(kept.items()):
        alone = [i for i, evidence in group if not any(evidence & other for j, other in group if j != i)]
        if len(group) > 1 and alone:
            every = " and ".join(str(i) for i, _ in group)
            which = "which cite no evidence in common" if len(group) == 2 else \
                f"and {' and '.join(map(str, alone))} cite{'s' if len(alone) == 1 else ''} no evidence the others cite"
            problems.append(f"pattern card {card} holds kept candidates {every}, {which}. A merged card rests on "
                            "shared sessions: give each candidate its own card, or cite the sessions they share")
    return problems


def candidate_problems(html, path, evidence_paths=()):
    if path is None:
        return ["candidates.json is required: record what this review considered (see SKILL.md)"]
    try:
        with open(path, encoding="utf-8") as f:
            record = json.load(f)
    except OSError:
        return ["candidates.json is missing or unreadable"]
    except (ValueError, UnicodeError):
        return ["candidates.json is not valid JSON"]
    if not isinstance(record, dict):
        return ["candidates.json must contain a review record"]

    problems = []
    required = {"review": dict, "areas": dict, "candidates": list, "openers_reviewed": int}
    for key, kind in required.items():
        if key not in record:
            problems.append(f"candidates.json is missing {key}")
        elif type(record[key]) is not kind:
            problems.append(f"candidates.json has invalid {key}")
    if problems:
        return problems

    review = record["review"]
    window = review.get("window")
    days = [to_date(d) if isinstance(d, str) else None for d in window] if isinstance(window, list) else []
    if not (isinstance(review.get("date"), str) and to_date(review["date"])) or len(days) != 2 or None in days or days[0] > days[1]:
        problems.append('review needs date ("YYYY-MM-DD") and window (["YYYY-MM-DD", "YYYY-MM-DD"]: the first day read, then the review day)')

    areas = record["areas"]
    for area in AREAS:
        verdict = areas.get(area)
        if area not in areas:
            problems.append(f"candidates.json is missing area {area}")
        elif not isinstance(verdict, dict):
            problems.append(f"area {area} must record a status and note")
        else:
            if verdict.get("status") not in ("checked", "not_available"):
                problems.append(f"area {area} has an invalid status")
            if not nonblank(verdict.get("note")):
                problems.append(f"area {area} needs a note")
    repeat = areas.get("repeat_work")
    if record["openers_reviewed"] < 0:
        problems.append("openers_reviewed must be nonnegative")
    elif isinstance(repeat, dict) and repeat.get("status") == "checked" and record["openers_reviewed"] == 0:
        problems.append("repeat_work is checked but openers_reviewed is 0")

    cards = PatternCards(html).ids
    linked, kept = set(), {}
    for i, candidate in enumerate(record["candidates"], 1):
        if not isinstance(candidate, dict):
            problems.append(f"candidate {i} must be an object")
            continue
        fields = ["id", "area", "pattern", "evidence", "decision", "reason"]
        if candidate.get("decision") == "kept":
            fields += ["card", "already_done", "existing_rule"]
        for field in fields:
            if field not in candidate:
                problems.append(f"candidate {i} is missing {field}")
        area = candidate.get("area")
        if area not in AREAS + (RETRO_AREA,):
            problems.append(f"candidate {i} has an unknown area")
        elif candidate.get("card") == "p-retro" and area != RETRO_AREA:
            problems.append(f"candidate {i} is the project retro card's candidate (p-retro): its area is retro, not {area}")
        elif area == RETRO_AREA and candidate.get("decision") == "kept" and candidate.get("card") != "p-retro":
            problems.append(f"candidate {i} has area retro, which only the project retro card's candidate (p-retro) uses")
        carried = candidate.get("from_last_review")
        if carried is not None:
            last = to_date(carried) if isinstance(carried, str) else None
            if last is None or None in days or len(days) != 2 or last > days[0]:
                problems.append(f"candidate {i} has from_last_review {json.dumps(carried)}; give the last review's date "
                                "(YYYY-MM-DD), on or before the window's first day, and only when the card keeps that review's evidence")
            elif candidate.get("decision") == "kept" and candidate.get("card") in cards and candidate["card"] not in carried_cards(html):
                problems.append(f"candidate {i} keeps the last review's evidence, so its card {candidate['card']} needs the "
                                f'"{CARRIED_PILL}" pill')
        if candidate.get("decision") not in ("kept", "dropped"):
            problems.append(f"candidate {i} has an invalid decision")
        if not nonblank(candidate.get("reason")):
            problems.append(f"candidate {i} needs a reason")
        evidence = candidate.get("evidence")
        valid_evidence = isinstance(evidence, list) and all(map(nonblank, evidence))
        if not valid_evidence:
            problems.append(f"candidate {i} needs a list of evidence IDs or metric blocks")
        for item in evidence if valid_evidence else []:
            if DATED_ID.match(item):
                problems.append(f"candidate {i} cites {item}, which is a date where the session's ID goes; "
                                "an evidence ID is the id beside the sample you opened, such as claude_code:da4f68dd")
        if candidate.get("decision") == "kept":
            card = candidate.get("card")
            if not nonblank(card) or card not in cards:
                problems.append(f"kept candidate {i} must point to a report pattern card")
            else:
                linked.add(card)
                if valid_evidence:
                    kept.setdefault(card, []).append((i, set(evidence)))
            done = candidate.get("already_done")
            rate = block_of(evidence, RATE_BLOCKS) if valid_evidence else None
            if done is None and rate:
                problems.append(f"kept candidate {i} rests on {rate}, which has its own rate ({RATE_BLOCKS[rate]}): "
                                "record already_done as [sessions that already do it, sessions where it applies]. "
                                "null is for evidence with no such rate")
            if done is not None:
                if not (isinstance(done, list) and len(done) == 2
                        and all(type(n) is int for n in done) and 0 <= done[0] <= done[1] and done[1] > 0):
                    problems.append(f"kept candidate {i} needs already_done as [sessions that already do it, "
                                    "sessions where it applies], or null")
                elif mostly_done(done):
                    problems.append(f"kept candidate {i}: {done[0]} of {done[1]} sessions already do this, "
                                    "so its evidence argues against a card. Drop it")
            if nonblank(card) and card in cards:
                problems += existing_rule_problems(html, i, card, candidate.get("existing_rule"))
            if valid_evidence and len(evidence) < 2 and card != ROUTINES_CARD and not (evidence and ":" not in evidence[0]):
                problems.append(f"kept candidate {i} needs at least two evidence IDs or one metric block")
    if len(cards) >= 3 and re.search(r'<section class="explore briefs-more"(?![^>]*\shidden\b)', html):
        problems.append("More to act on in this report is for a page with one or two cards: hide it")
    for card in sorted(cards - linked):
        problems.append(f"pattern card {card or '(missing id)'} has no kept candidate")
    problems += merged_card_problems(kept) + routines_problems(html, record) + principles_problems(html, record, evidence_paths)
    problems += more_to_act_on_problems(html, record, cards) + coverage_problems(html, record)
    problems += skills_problems(html, record) + sample_problems(html, record)
    problems += usage_saving_problems(html, record, evidence_paths)
    if evidence_paths:
        problems += evidence_problems(html, record, evidence_paths)
        problems += first_review_problems(html, evidence_paths)
    return problems


def more_to_act_on_problems(html, record, cards):
    """A page with one or two cards points to what else the report holds to act on."""
    overview = re.search(r'<div[^>]*\bid="overview"[^>]*>', html)
    findings = re.search(r'<div[^>]*\bid="part-2"[^>]*>', html)
    if not 1 <= len(cards) <= 2 or (overview and 'data-history="sparse"' in overview[0]) \
            or (findings and re.search(r'data-findings-state="(?:none|sparse)"', findings[0])):
        return []
    shown = re.search(r'<section class="explore briefs-more"(?![^>]*\shidden\b)[^>]*>(.*?)</section>', html, re.S)
    skills = record.get("skills") if isinstance(record.get("skills"), dict) else {}
    rows = []
    if isinstance(skills.get("fix"), list) and skills["fix"]:
        rows.append(("#fix-first", "Skills to fix", "skills.fix names skills that need a fix"))
    if any(s.get("state") == "missing" for s in scope_sources(html)):
        rows.append(("#scope-details", "More AI sessions", "Report sources lists an app or export that isn't included"))
    return [f'the page has {len(cards)} recommendation{"s" if len(cards) > 1 else ""} and {why}, so show "More to act on in this report" '
            f'(section.briefs-more, without hidden) with its {name} row (href="{href}")'
            for href, name, why in rows if not shown or f'href="{href}"' not in shown[1]]


def first_saved_day(html):
    """The first day with a saved session: SCOPE.first_day, or the Monday of the earliest CUBE week with sessions
    when the report has no first_day. The second value says whether the day is exact."""
    first = to_date(str(scope_of(html).get("first_day", "")))
    if first:
        return first, True
    at = html.find("const CUBE = ")
    try:
        cube = json.JSONDecoder().raw_decode(html, at + 13)[0] if at != -1 else []
    except ValueError:
        return None, False
    weeks = [to_date(str(r.get("week", ""))) for r in cube if isinstance(r, dict) and (r.get("sessions") or 0) > 0] if isinstance(cube, list) else []
    weeks = [w for w in weeks if w]
    return (min(weeks), False) if weeks else (None, False)


def coverage_problems(html, record):
    """The Overview's coverage line gives the review window once, in the one form every report uses."""
    overview = re.search(r'<div[^>]*\bid="overview"[^>]*>', html)
    if not overview or 'data-history="sparse"' in overview[0]:
        return []   # a sparse Overview hides the line; "What this review includes" gives the dates
    line = re.search(r'<p class="[^"]*\breport-span\b[^"]*"[^>]*>(.*?)</p>', html, re.S)
    form = ('"This review reads your sessions from <first day> to <review day>[, since your last review]. Charts and 4-week numbers '
            'run through <Sunday of the END week>, the end of the last full week, and skills were checked on <review day>." '
            'A first review of the most recent sessions starts "This review reads your most recent <count> sessions, from <first day> to <review day>."')
    if not line:
        return [f"the Overview has no coverage line (p.report-span); under the h1, write {form}"]
    text = plain(line[1])
    if text.startswith("This review reads a sample of your claude.ai sessions from "):
        return []   # claude.ai without an export: its two days are the sampled sessions' own
    if not re.match(r"This review reads your (sessions|most recent [\d,]+ sessions,) from ", text):
        return [f'the coverage line reads "{text[:80]}"; write it in this form: {form}']
    problems = []
    said = [(m[:3].lower(), int(d)) for m, d, _ in DATE.findall(text)]
    review = record.get("review") if isinstance(record.get("review"), dict) else {}
    window = review.get("window") if isinstance(review.get("window"), list) else []
    days = [to_date(d) for d in window + [review.get("date")] if isinstance(d, str)]
    if len(window) == 2 and len(days) == 3 and None not in days:
        key = lambda d: (d.strftime("%b").lower(), d.day)
        first, exact = first_saved_day(html)
        if first and first > days[0]:
            # apps kept nothing older: the line starts on the first saved session, the day the Habits page gives
            starts = [key(first)] if exact else [key(first + dt.timedelta(days=i)) for i in range(7)]
            if not said or said[0] not in starts:
                problems.append(f"the coverage line starts on the window's first day, but the first saved session is "
                                f"{'on' if exact else 'in the week of'} {first:%b} {first.day}, {first.year}, and the Habits page starts "
                                "there; start the line on SCOPE.first_day (fill_report.py writes it)")
        elif len(said) < 1 or said[0] != key(days[0]):
            problems.append(f"the coverage line's dates don't match review.window ({window[0]} to {window[1]}); "
                            "it reads from the window's first day to the review day")
        if len(said) < 2 or said[1] not in (key(days[1]), key(days[2])):
            problems.append(f"the coverage line's dates don't match review.window ({window[0]} to {window[1]}); "
                            "it reads from the window's first day to the review day")
    end = re.search(r'const END = "(\d{4}-\d{2}-\d{2})";', html)
    through = re.search(r"run through (" + MONTHS + r") (\d{1,2})\b", text)
    sunday = to_date(end[1]) + dt.timedelta(days=6) if end and to_date(end[1]) else None
    if through and sunday and (through[1][:3].lower(), int(through[2])) != (sunday.strftime("%b").lower(), sunday.day):
        problems.append(f'the coverage line says charts run through {through[1]} {through[2]}, but the END week closes on '
                        f'{sunday:%b} {sunday.day}; take the Sunday from END')
    return problems


def area_data(data):
    """The areas a collector run has something to read for: {area: what it holds and where}."""
    block = lambda name: data.get(name) if isinstance(data.get(name), dict) else {}
    count = lambda value: value if number(value) else 0
    held = {}
    labels = data.get("label_samples")
    briefed = block("last_4_weeks").get("briefed")
    if isinstance(labels, list) and labels:
        held["briefing"] = f"{len(labels)} labeled session starts (label_samples)"
    elif isinstance(briefed, dict) and count(briefed.get("sessions_now")):
        held["briefing"] = f"{briefed['sessions_now']} new-work sessions with a briefed rate (last_4_weeks.briefed)"
    for area, name, field, what in (
            ("verification", "agent_checks", "sessions_with_edits", "sessions with edits"),
            ("corrections", "corrections", "followups", "follow-up messages"),
            ("usage", "usage", "metered_sessions", "sessions with usage numbers"),
            ("delegation", "delegation", "sessions", "sessions with delegation counts")):
        if count(block(name).get(field)):
            held[area] = f"{block(name)[field]} {what} ({name})"
    openers = block("automation").get("opener_sample")
    rows = sum(len(v) for v in openers.values() if isinstance(v, list)) if isinstance(openers, dict) else 0
    if rows:
        held["repeat_work"] = f"{rows} opening messages (automation.opener_sample)"
    return held


def area_problems(record, data):
    """An area is not_available only when the collector has nothing on it. Skipping what it read is no reason."""
    areas = record["areas"]
    return [f"area {area} is not_available, but the collector read {what}. Read it and mark the area checked, "
            "with what you read in its note; not_available is for an area the collector has nothing on"
            for area, what in area_data(data).items()
            if isinstance(areas.get(area), dict) and areas[area].get("status") == "not_available"]


def signal_problems(record, paths):
    """Each strong signal in a review-window run of the collector was considered: it has a candidate.
    Each area that run has data for was read."""
    problems = []
    candidates = [c for c in record["candidates"] if isinstance(c, dict)]
    for path in paths:
        with open(path, encoding="utf-8") as f:   # collector_evidence already read it as JSON with a preflight block
            data = json.load(f)
        # Signals are judged over the review window. The 4-week numbers are the exception: they cover the same four
        # weeks in any run, and only a --trend run has them, which the saved review-window run usually isn't
        whole_history = data["preflight"].get("all_history")
        if not whole_history:
            problems += area_problems(record, data)
        for what, area, blocks in strong_signals(data):
            if whole_history and not blocks[0].startswith("last_4_weeks."):
                continue
            covered = any((area and c.get("area") == area) or block_of(c.get("evidence") if isinstance(c.get("evidence"), list) else [], blocks)
                          for c in candidates)
            if not covered:
                how = f"in the {area} area, or one citing {blocks[0]}" if area else f"citing {blocks[0]}"
                problems.append(f"no candidate considers a strong signal: {what}. Record one {how}, kept or dropped with its reason")
    return list(dict.fromkeys(problems))


def saving_percent(markup):
    """The share of usage a savings line gives, as a whole percent, or None. Its tooltip isn't part of the line."""
    said = plain(re.sub(r'<span class="term-card".*', "", markup, flags=re.S))
    m = re.search(r"\babout (\d+%|half|a third|a quarter|a fifth|a tenth|two thirds) of (?:your |the )?[^.]*\busage\b", said, re.I)
    if not m:
        return None
    words = {"half": 50, "a third": 33, "a quarter": 25, "a fifth": 20, "a tenth": 10, "two thirds": 67}
    return int(m[1][:-1]) if m[1].endswith("%") else words[m[1].lower()]


def usage_saving_problems(html, record, paths):
    """The helper-agent card's saving is the collector's lookup carry, never the crowded sessions' whole usage, and two
    cards that share sessions don't claim more of those sessions' usage than they used. Beside the long-session card, it
    stands only when it saves something of its own ("Delegation" in SKILL.md)."""
    data = None
    for path in paths:
        try:
            with open(path, encoding="utf-8") as f:
                run = json.load(f)
        except (OSError, ValueError, UnicodeError):
            continue
        if isinstance(run, dict) and isinstance(run.get("delegation"), dict) and not (run.get("preflight") or {}).get("all_history"):
            data = run
            break
    problems = []
    lines = {}
    for card in re.finditer(r'<article\b([^>]*)>.*?</article>', html, re.S):
        cid = re.search(r'\bid="([^"]+)"', card[1])
        if not re.search(r'\bclass="icard\b', card[1]) or not cid:
            continue
        saves = re.search(r'<p class="try-saves">(.*?)</p>', card[0], re.S)
        if saves:
            lines[cid[1]] = saves[1]
    if data is None:
        return problems
    deleg = data["delegation"]
    kept = [c for c in record.get("candidates") or [] if isinstance(c, dict) and c.get("decision") == "kept"
            and isinstance(c.get("evidence"), list)]
    helper_cards = {c.get("card") for c in kept if c.get("area") == "delegation"}
    long_cards = {c.get("card") for c in kept if block_of(c["evidence"], ("usage.long_share", "usage.long_sessions"))} - helper_cards
    whole = deleg.get("read_heavy_usage_share")
    own = deleg.get("lookup_carry_share_without_long")
    for card in sorted(helper_cards):
        if helper_covered_by_long(own, long_cards):
            problems.append(f"{card}: the long-session card ({', '.join(sorted(long_cards))}) already covers this helper-agent card's saving: "
                            f"delegation.lookup_carry_share_without_long is {own:.1%}, which rounds to 0%. Drop the delegation candidate "
                            "with that reason (see \"Delegation\" in SKILL.md)")
            continue
        pct = saving_percent(lines.get(card, ""))
        if pct is None:
            continue
        if isinstance(whole, (int, float)) and pct >= round(whole * 100):
            problems.append(f"{card}: the helper-agent saving, about {pct}%, is the whole usage of the sessions crowded with lookups "
                            f"(delegation.read_heavy_usage_share, {whole:.0%}); those sessions keep their building in the main session. "
                            "Give delegation.lookup_carry_share (see \"Delegation\" in SKILL.md)")
            continue
        # the long-session card's re-reading already counts the lookups carried past the long line
        beside_long = any(saving_percent(lines.get(other, "")) is not None for other in long_cards)
        key = helper_saving_field(beside_long)
        want = deleg.get(key)
        if isinstance(want, (int, float)) and pct != whole_percent(want):
            problems.append(f"{card}: the helper-agent saving is about {pct}%, but delegation.{key} is {want:.1%}; "
                            f"give that number, rounded to a whole percent")
        reread = deleg.get("read_heavy_reread_share")
        if beside_long and isinstance(whole, (int, float)) and isinstance(reread, (int, float)) and pct + reread * 100 > whole * 100 + 0.5:
            problems.append(f"{card}: with the long-session card's re-reading in the same sessions ({reread:.0%}), the two savings claim "
                            f"{pct + reread * 100:.0f}% of usage from sessions that used {whole:.0%}; give delegation.lookup_carry_share_without_long")
    return problems


def on_claude_ai(path):
    with open(path, encoding="utf-8") as f:
        return str(json.load(f)["review"].get("app", "")).strip().lower() == "claude.ai"


def named(name, markup):
    return re.search(r"(?<![\w-])" + re.escape(name) + r"(?![\w-])", plain(markup), re.I)


def says_count(text, n):
    words = [str(n)] + ([NUMBER_WORDS[n]] if n < len(NUMBER_WORDS) else [])
    return any(re.search(r"(?<![\w-])" + w + r"(?![\w-])", text, re.I) for w in words)


def skills_problems(html, record):
    """The Skills page, the Overview and the log count the same skills, and each skill has one fix."""
    tag = re.search(r'<div[^>]*\bid="part-3"[^>]*>', html)
    if not tag or 'data-skills-state="none"' in tag.group(0):
        return []
    skills = record.get("skills")
    if not isinstance(skills, dict):
        return ["candidates.json is missing skills: record how many skills were checked and which need a fix, a look or couldn't be checked (see SKILL.md)"]
    lists = {key: skills.get(key, []) for key in ("fix", "look", "unverified")}
    if type(skills.get("checked")) is not int or any(not isinstance(v, list) or not all(map(nonblank, v)) for v in lists.values()):
        return ["candidates.json skills needs checked (a number) and fix, look and unverified (lists of skill names)"]
    problems = []
    every = [n for v in lists.values() for n in v]
    current = skills["checked"] - len(set(every))
    part = html[tag.start():]
    part = part[:part.find('id="part-1"')] if 'id="part-1"' in part else part
    headline = plain((re.search(r'<p class="headline">(.*?)</p>', part, re.S) or [None, ""])[1])
    scan_line = plain((re.search(r'<p class="part-meta">(.*?)</p>', part, re.S) or [None, ""])[1])
    review = record.get("review") if isinstance(record.get("review"), dict) else {}
    local = str(review.get("app", "")).strip().lower() != "claude.ai"   # on claude.ai some skills can only be listed
    if skills["checked"] > 0:
        checks = skills.get("checks")
        if not (isinstance(checks, list) and checks and all(c in SKILL_CHECKS for c in checks)):
            problems.append("skills.checks is required when skills were checked: list the checks that ran, from "
                            + ", ".join(SKILL_CHECKS) + ' (the steps of "1. Skill freshness")')
        elif current > 0 and set(checks) == {"inventory"}:
            problems.append(f"{current} skills count as up to date, but skills.checks lists only the inventory, which shows a skill exists; "
                            "run the fact check or the release scan, or name the skills in skills.unverified and say why in the scan line")
        elif local and set(checks) == {"inventory"}:
            problems.append("skills.checks lists only the inventory, which shows which skills exist and whether copies differ. "
                            "The fact check and the health check read skill files on this computer, so they can always run: "
                            "run both on the skills they wrote, then record them in skills.checks")
        elif local and len(set(lists["unverified"])) == skills["checked"]:
            problems.append(f"all {skills['checked']} skills are in skills.unverified, so the skill check reached none of them. "
                            "Skill files are on this computer: run the fact check and the health check on the skills they wrote, "
                            "and leave in skills.unverified only the skills a check couldn't reach")
        if lists["unverified"] and not scan_line:
            problems.append(f"skills.unverified names {len(lists['unverified'])} skills, but the Skills page has no scan line (p.part-meta) "
                            "saying what couldn't be checked and why")
        if not lists["fix"] and not lists["look"] and current > 0 \
                and not (re.search(r"\bup to date\b", headline, re.I) and says_count(headline, current)):
            problems.append(f"the Skills page has no rows and its summary doesn't say the {current} skills checked are up to date; "
                            f'with nothing to fix, say what was checked ("All {current} skills you use are up to date.")')
    for name in sorted({n for n in every if every.count(n) > 1}):
        problems.append(f"skills lists {name} more than once; a skill counts once: fix when it has a row in Skills to fix, look when it appears only in Worth a look")
    if skills["checked"] < len(set(every)):
        problems.append(f"skills.checked is {skills['checked']} but {len(set(every))} skills are named; checked counts every skill the review looked at")

    cut = lambda text, *marks: min([text.find(m) for m in marks if m in text] or [len(text)])
    start = part.find('id="fix-first"')
    fix_part = part[start:][:cut(part[start:], ">Worth a look</h3>", 'class="skills-empty"')] if start != -1 else ""
    start = part.find(">Worth a look</h3>")
    look_part = part[start:][:cut(part[start:], 'class="skills-empty"')] if start != -1 else ""
    rows = [r for r in re.findall(r"<tr\b[^>]*>(.*?)</tr>", fix_part, re.S) if "<th" not in r]

    fix, cards = lists["fix"], PatternCards(html).ids
    for name in fix:
        if not named(name, fix_part):
            problems.append(f"skills.fix names {name}, which no Skills to fix row names")
    if len(rows) > len(fix):
        problems.append(f"Skills to fix has {len(rows)} rows for the {len(fix)} skills in skills.fix; one row per skill that needs a change, and one problem gets one row")
    # A row of installed skills that are only behind their source carries "update": true in the content file, and
    # fill_report.py then says "have updates" in the note under the heading and in "More to act on". Without the
    # mark both say every skill in the table gives wrong information or doesn't work.
    behind = [plain(r) for r in rows if re.search(r"\b(?:has an update|have updates)\b", plain(r))]
    if behind:
        note = plain((re.search(r'<p class="sec-note">(.*?)</p>', fix_part, re.S) or [None, ""])[1])
        more = re.search(r'<section class="explore briefs-more"(?![^>]*\shidden\b)[^>]*>.*?<a class="dest" href="#fix-first">'
                         r'.*?<span class="dest-d">(.*?)</span>.*?</section>', html, re.S)
        if "source" not in note or (more and "update" not in plain(more[1])):
            problems.append(f'"{behind[0][:60]}" is a row of skills that only have updates, but the report says the skills in '
                            'Skills to fix give wrong information or don\u2019t work; add "update": true to that row in the '
                            'content file and fill the report again')
    look_rows = [r for r in re.findall(r"<tr\b[^>]*>(.*?)</tr>", look_part, re.S) if "<th" not in r]
    issue_cells = [(re.search(r"<td\b[^>]*>(.*?)</td>", r, re.S) or [None, ""])[1] for r in look_rows]
    for name in lists["look"]:
        if not named(name, look_part):
            problems.append(f"skills.look names {name}, which no Worth a look row names")
        elif not any(named(name, cell) for cell in issue_cells):
            problems.append(f"skills.look names {name}, but no Worth a look issue cell names it; the issue names its skill, "
                            "so a reader scanning the Issue column can tell which skill a row is about")
    if fix:
        # Skills that are only behind their source have updates; only the others need a fix. fill_report.py marks
        # their row data-update, and when every row is one it writes the note "None is confirmed wrong".
        note = plain((re.search(r'<p class="sec-note">(.*?)</p>', fix_part, re.S) or [None, ""])[1])
        all_updates = "None is confirmed wrong" in note
        wrong = {n for n in fix if not all_updates and any(named(n, r) for r in re.findall(r"<tr(?![^>]*\bdata-update\b)[^>]*>(.*?)</tr>", fix_part, re.S))}
        updates = len(fix) - len(wrong)
        overview = re.search(r'<div[^>]*\bid="overview"[^>]*>', html)
        line = re.search(r'<a class="dest" href="#part-3">.*?<span class="dest-d">(.*?)</span>', html, re.S)
        places = [("the Skills summary", headline)]
        if line and not (overview and 'data-history="sparse"' in overview.group(0)):
            places.append(("the Overview's Skills line", plain(line[1])))
        for where, text in places:
            if not updates:
                if not says_count(text, len(fix)):
                    problems.append(f"{where} doesn't give the {len(fix)} skills that need a fix"
                                    + ("; the summary, the rows and the log count the same skills" if where == "the Skills summary" else ""))
                continue
            fixes = re.findall(r"([\w-]+)(?: [\w-]+){0,3}? needs? a fix", text, re.I)
            if (not wrong and fixes) or (wrong and (not says_count(text, len(wrong)) or any(says_count(f, len(fix)) for f in fixes))) \
                    or not says_count(text, updates) or not re.search(r"\bha(?:s an update|ve updates)\b", text, re.I):
                want = (f"{updates} installed skills have updates" if not wrong else
                        f"{len(wrong)} need a fix, and {updates} installed skills have updates")
                problems.append(f"{where} counts the {len(fix)} skills in Skills to fix as needing a fix, but {updates} of them only have "
                                f"updates at their source and nothing confirmed them wrong; say \"{want}\""
                                + (f': "need a fix" counts only the {len(wrong)} confirmed wrong or broken' if wrong else ""))

    held = skills.get("fixed_by_card") or {}
    if not isinstance(held, dict):
        problems.append("skills.fixed_by_card must map a skill name to the id of the card that holds its fix")
        held = {}
    for name, card in held.items():
        if name not in fix or card not in cards:
            problems.append(f"skills.fixed_by_card: {name} must be in skills.fix and point to a pattern card in the report")
            continue
        article = re.search(rf'<article\b[^>]*id="{re.escape(card)}"[^>]*>.*?</article>', html, re.S)
        if not article or not any(named(name, pre) for pre in re.findall(r"<pre>(.*?)</pre>", article[0], re.S)):
            problems.append(f"{card}: the prompt doesn't name {name}, which skills.fixed_by_card says it fixes")
        row = next((r for r in rows if named(name, re.sub(r"<pre>.*?</pre>", "", r, flags=re.S))), "")
        if "<pre>" in row or f'href="#{card}"' not in row:
            problems.append(f"{name}: recommendation card {card} holds its fix, so its Skills to fix row links to that card (href=\"#{card}\") and has no prompt of its own; one problem gets one fix")
    for row in rows:
        if "<pre>" not in row and not any(f'href="#{card}"' in row for card in held.values()):
            problems.append(f'"{plain(row)[:60]}": a Skills to fix row needs its prompt, or a link to the card recorded in skills.fixed_by_card')

    text = plain(re.sub(r"<(style|script)\b.*?</\1>", " ", html, flags=re.S | re.I))
    log = re.search(r"Skills: (\d+) stale · (\d+) review · (\d+) current(?: · (\d+) unchecked)?", text)
    if log:
        want = (len(fix), len(lists["look"]), skills["checked"] - len(set(every)), len(lists["unverified"]))
        if tuple(int(n or 0) for n in log.groups()) != want:
            problems.append(f'the log says "{log.group(0)}" but the record gives {want[0]} stale · {want[1]} review · {want[2]} current · {want[3]} unchecked; '
                            "these count skills (stale is skills.fix, review is skills.look), and with the unchecked ones they add up to skills.checked")
    return problems


def sample_problems(html, record):
    """On claude.ai a finding rests on the sessions opened in full, never on the ones only listed from summaries."""
    review = record.get("review") or {}
    if str(review.get("app", "")).strip().lower() != "claude.ai":
        return []
    sessions = review.get("sessions")
    if not isinstance(sessions, dict) or type(sessions.get("listed")) is not int or type(sessions.get("opened")) is not int:
        return ["review.sessions is required on claude.ai: {\"listed\": sessions the past-chat tools returned, \"opened\": sessions read in full}"]
    listed, opened = sessions["listed"], sessions["opened"]
    problems = []
    if not 0 <= opened <= listed:
        problems.append(f"review.sessions says {opened} opened of {listed} listed; opened sessions are among the listed ones")
    cited = {e for c in record.get("candidates", []) if isinstance(c, dict) and c.get("decision") == "kept"
             for e in (c.get("evidence") if isinstance(c.get("evidence"), list) else []) if isinstance(e, str) and ":" in e}
    if len(cited) > opened:
        problems.append(f"kept candidates cite {len(cited)} sessions but only {opened} were opened; a finding rests on sessions opened in full")
    for card in re.findall(r"<article\b[^>]*class=\"icard[^\"]*\"[^>]*>.*?</article>", html, re.S):
        cid = (re.search(r'id="([^"]+)"', card) or [None, "a pattern card"])[1]
        parts = re.findall(r'<h3>(.*?)</h3>|<p class="ic-summary">(.*?)</p>|<div class="ic-ev">(.*?)</div>', card, re.S)
        words = plain(" ¶ ".join("".join(part) for part in parts))
        for n in sorted({int(n.replace(",", "")) for n in SESSION_COUNT.findall(words)}):
            if n > opened and n != listed:
                problems.append(f"{cid}: counts {n} sessions, but this review opened {opened} in full and listed {listed}; "
                                f'what happened inside sessions is counted in the opened ones ("9 of the {opened} sessions opened"), never scaled up')
    text = plain(re.sub(r"<(style|script)\b.*?</\1>", " ", html, flags=re.S | re.I))
    if re.search(r"\bread from summaries\b", text, re.I):
        problems.append(f'"read from summaries" blurs what was read; say {listed} sessions listed from summaries and {opened} opened in full')
    log = re.search(r"Sessions: ([\d,]+) listed from summaries · ([\d,]+) opened in full", text)
    if log and (int(log[1].replace(",", "")), int(log[2].replace(",", ""))) != (listed, opened):
        problems.append(f'the log says "{log.group(0)}" but review.sessions gives {listed} listed and {opened} opened')
    return problems


def without_drawn_charts(html):
    """Drop what prerender.py drew into #trends: that text is the template script's own output.

    Keeps #automate-next, the repeat-work rows the review writes, which the script moves in
    among the charts. Both are found by balanced tags, since they hold nested sections."""
    found = element_by_id(html, "trends", "section")
    if not found:
        return html
    start, end = found
    opening = html[start:html.index(">", start) + 1]
    if "data-static" not in opening:
        return html
    section = html[start:end]
    rows = element_by_id(section, "automate-next")
    kept = section[rows[0]:rows[1]] if rows else ""
    return html[:start] + opening + kept + "</section>" + html[end:]


NO_ACTIVITY = re.compile(r"\b(no activity|weren[’']t active|were not active|didn[’']t use|did not use|haven[’']t used|have not used|"
                         r"you were away|nothing happened)\b", re.I)
ZERO_PERCENT = re.compile(r"(^|[^\d.,])0(\.0+)?\s?%")


def data_check_problems(html, paths):
    """A data check (fill_report.py --data-check) stands in for a report when the review window held no session:
    it says what was checked and how to add sessions, and makes no finding and no number about the user."""
    problems = []
    window = None
    for path in paths:
        try:
            with open(path, encoding="utf-8") as f:
                pre = json.load(f).get("preflight") or {}
        except (OSError, ValueError, UnicodeError, AttributeError):
            problems.append(f"--evidence {path} is missing or isn't JSON; save the collector's output with collect.py --out")
            continue
        if not pre.get("all_history"):
            window = pre
    if window is None:
        return problems + ["pass the review-window run as --evidence: the data check's dates come from it"]
    if window.get("status") != "no_session_evidence":
        problems.append("the review-window run found sessions, so this needs a report, not a data check")
    if 'id="overview" data-history="no-sessions"' not in html:
        problems.append('a data check sets data-history="no-sessions" on #overview; build it with fill_report.py --data-check')
    script = re.search(r"const CHECK_WINDOW = (\[[^\]]*\]);", html)
    if not script or json.loads(script[1]) != [window.get("from"), window.get("to")]:
        problems.append("CHECK_WINDOW isn't the review window the collector read (preflight from and to)")
    markup = re.sub(r"<script\b[^>]*>.*?</script>|<style>.*?</style>", "", html, flags=re.I | re.S)
    if re.search(r'<article\b[^>]*class="icard', markup):
        problems.append("a data check shows no recommendation card")
    text = plain(markup)
    if ZERO_PERCENT.search(text):
        problems.append("a data check shows no percentage: with no session in the window, every rate is unavailable, not 0%")
    said = NO_ACTIVITY.search(text)
    if said:
        problems.append(f'"{said[0]}": finding no session doesn\u2019t mean the user wasn\u2019t active; say what was checked instead')
    return problems


def nonblank(value):
    return isinstance(value, str) and bool(value.strip())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("report")
    ap.add_argument("--candidates", help="review candidate record (required)")
    ap.add_argument("--template", default=DEFAULT_TEMPLATE)
    ap.add_argument("--evidence", action="append", default=[], metavar="COLLECT_JSON",
                    help="collect.py output saved with --out: the review-window run, then the --all-history run, which adds the "
                         "4-week numbers and the sessions of apps the window run didn't read. Required for a local review; leave it out on claude.ai")
    ap.add_argument("--app-gap-reviewed", action="append", default=[], metavar="APP:MEASURE",
                    help="one app's rate is far from the others and you read its sessions and found the difference real, e.g. codex:restarts")
    ap.add_argument("--data-check", action="store_true",
                    help="the page is a data check (fill_report.py --data-check), made when the review window held no session; "
                         "it has no candidate record")
    a = ap.parse_args()
    html = open(a.report, encoding="utf-8").read()
    html = without_drawn_charts(html)
    if a.data_check:
        problems = data_check_problems(html, a.evidence)
    else:
        problems = candidate_problems(html, a.candidates, a.evidence)
    is_template = os.path.exists(a.template) and os.path.samefile(a.report, a.template)
    if not a.data_check and not a.evidence and not is_template and not problems and not on_claude_ai(a.candidates):
        problems.append("--evidence is required for a local review: save the review-window run with collect.py --days N --out <file> "
                        "and pass that file, so cited sessions and review.window can be checked")

    styles = style_of(html)
    if len(styles) != 1:
        problems.append(f"expected exactly one <style> block, found {len(styles)}")
    if os.path.exists(a.template):
        tstyle = style_of(open(a.template, encoding="utf-8").read())
        if styles and tstyle:
            h = lambda s: hashlib.sha256(s.encode()).hexdigest()
            if h(styles[0]) != h(tstyle[0]):
                problems.append("the <style> block differs from report-template.html; copy it unchanged")
    else:
        problems.append(f"template not found at {a.template}; can't compare styles")

    if not re.match(r"\s*<!doctype html>", html, re.I):
        problems.append("missing <!doctype html> on the first line; without it the browser lays the page out in quirks mode")
    if not re.search(r'<html lang="', html):
        problems.append('missing <html lang="..."> from the template')
    if not re.search(r'<main[ >]', html):
        problems.append('missing <main class="wrap"> from the template')
    if not re.search(r'<meta charset="utf-8">', html, re.I):
        problems.append('missing <meta charset="utf-8">; without it browsers garble the dashes, dots and quotes')
    if not re.search(r'<meta name="viewport" content="width=device-width', html, re.I):
        problems.append('missing <meta name="viewport">; without it phones shrink the report to desktop width and the text is too small to read')
    for font in REPORT_FONTS:
        if f'@font-face {{ font-family: "{font}"; src: url(data:font/woff2;base64,' not in html:
            problems.append(f"missing embedded report font: {font}")
    if 'class="brand-logo"' not in html:
        problems.append("missing the Second Look logo in the header")
    if 'rel="icon"' not in html:
        problems.append("missing the favicon link from the template's <head>")
    for i in REQUIRED_IDS:
        if f'id="{i}"' not in html:
            problems.append(f'missing section id="{i}"')
    # The schedule and deleted-history controls share the panel styling.
    # Apply recommendation rules only to full recommendations and inline fixes.
    report_markup = re.sub(r'<script\b[^>]*>.*?</script>', '', html, flags=re.I | re.S)
    panels = wordless = 0
    for match in re.finditer(r'<section class="(try(?: [^"]*)?)"[^>]*>.*?</section>', report_markup, re.S):
        classes = set(match[1].split())
        if classes.intersection({'try-schedule', 'work-mix-gap', 'cut-card'}):
            continue
        panel = match[0]
        pid = (re.search(r'id="([^"]+)"', panel) or [None, "a recommendation panel"])[1]
        savings = re.findall(r'<p class="try-saves">(.*?)</p>', panel, re.S)
        if re.fullmatch(r"try-retro(?:-\d+)?", pid):
            # the project retro card gives no saving (SKILL.md, "Project retro")
            if savings:
                problems.append(f'{pid}: the project retro card shows no saving; remove its try-saves line')
        elif 'try-inline' not in classes and len(savings) != 1:
            problems.append(f'{pid}: keep one <p class="try-saves"> line saying what it saves')
        if not re.search(r'data-app="(codex|claude-desktop|copy)"', panel) or 'data-app-name="' not in panel:
            problems.append(f'{pid}: set data-app (codex, claude-desktop or copy) and data-app-name on the recommendation panel')
        if not re.search(r'<div class="try-head">.*?<div class="fix-actions" hidden><button type="button" class="fix-approve">', panel, re.S):
            problems.append(f'{pid}: keep the Open in <app> button in the panel head (div.try-head) as in the template')
        if 'fix-decline' in panel:
            problems.append(f'{pid}: remove the Decline button; panels have only Open in <app>')
        prompt = re.search(r'<details class="nested try-prompt">.*?<pre>(.*?)</pre>', panel, re.S)
        if not prompt:
            problems.append(f'{pid}: put the prompt in the "View prompt" fold (details.try-prompt)')
        else:
            app_name = htmllib.unescape((re.search(r'data-app-name="([^"]*)"', panel) or [None, ""])[1])
            problems += [f"{pid}: {message}" for message in prompt_problems(htmllib.unescape(re.sub(r"<[^>]+>", "", prompt[1])), app_name)]
        for line in savings:
            said = plain(re.sub(r'<span class="term-card".*', "", line, flags=re.S))
            panels += 1
            wordless += not re.search(r"\d|\babout\b", said, re.I)
            problems += [f"{pid}: the try-saves line {message}" for message in saves_problems(said)]
            if not re.search(r"\babout\b", line, re.I):
                continue
            trigger = re.search(r'<span class="term" tabindex="0" aria-describedby="([^"]+)">', line)
            tooltip = re.search(r'<span class="term-card" role="tooltip" id="([^"]+)">.*?<span class="saves-how">\s*[^\s<]', line, re.S)
            if not trigger or not tooltip or trigger[1] != tooltip[1]:
                problems.append(f'{pid}: put the savings calculation in a tooltip linked from the focusable estimate')
    if panels >= 3 and wordless * 2 > panels:
        problems.append(f"{wordless} of {panels} savings lines give no estimate; start from each card's own count (how often it came up, what each time cost) "
                        "and keep a words-only line for a saving nobody counted")
    cards = re.findall(r'<article\b[^>]*class="icard[^"]*"[^>]*>\s*<div class="ic-head">(?:<span class="rank">(\d+)</span>)?', html)
    card_ids = re.findall(r'<article id="([^"]+)" class="icard\b', html)
    if "p-retro" in card_ids and card_ids[-1] != "p-retro":
        problems.append("p-retro: the project retro card always comes last among the cards")
    if cards != [str(i + 1) for i in range(len(cards))]:
        problems.append('number the pattern cards 1, 2, 3 in order: <span class="rank">1</span> first in each .ic-head')
    for t in REQUIRED_TEXT:
        if t not in html:
            problems.append(f'missing "{t}"')
    # overview, then recommendations, then skills, then habits last
    order = [html.find(f'id="{i}"') for i in SECTION_ORDER]
    if -1 not in order and order != sorted(order):
        problems.append("pages out of order: overview, recommendations, skills, then habits")
    markup = re.sub(r"<style>.*?</style>", "", html, flags=re.S)
    for needle, why in FORBIDDEN.items():
        if needle in markup:
            problems.append(f'found "{needle}": {why}')
    if re.search(r"<script[^>]+src=", html):
        problems.append("external scripts aren't allowed; keep the template's inline script")
    if not is_template:
        for needle, why in SAMPLE.items():
            if needle in markup:
                problems.append(why)
    problems += script_problems(html, a.app_gap_reviewed)

    for label in re.findall(r'class="conf [a-z]+">([^<]+)<', html):
        if label.strip() not in CHIPS:
            problems.append(f'unknown how-sure chip "{label.strip()}"')
    for label in re.findall(r'class="pill [a-z0-9]+">([^<]+)<', html):
        label = htmllib.unescape(label).strip()
        if label not in PILLS:
            problems.append(f'unknown state pill "{label}"')

    # status colours never grade the user's habits
    if re.search(r'class="[^"]*\b(up-bad|down-good|chg-good|chg-bad)\b', html):
        problems.append("green/red change classes used on the user's numbers; changes are plain text")

    problems += lint_problems(markup)
    problems += contrast_problems(markup)
    problems += summary_problems(html)
    problems += headline_problems(html)
    problems += menu_problems(html)
    problems += review_log_problems(html)
    problems += carried_problems(html)
    problems += wording_problems(markup)
    problems += card_problems(report_markup)
    problems += since_problems(html)
    problems += project_name_problems(report_markup, project_names(a.evidence))

    if problems:
        try:
            import signal
            signal.signal(signal.SIGPIPE, signal.SIG_DFL)
        except (AttributeError, ValueError):
            pass
        print("Design check failed:")
        for p in problems:
            print(" -", p)
        sys.exit(1)
    print("Design check passed.")


if __name__ == "__main__":
    main()
