#!/usr/bin/env python3
"""Build a report from its content file and the report template.

Usage: python3 fill_report.py CONTENT.json --candidates CANDIDATES.json --out REPORT.html
           [--evidence WINDOW.json] [--evidence HISTORY.json] [--schedule STATUS.json]
           [--state-dir DIR] [--template report-template.html] [--no-finish]
       python3 fill_report.py --data-check --evidence WINDOW.json --evidence HISTORY.json --out DATA-CHECK.html

When the review-window run found no session (preflight status no_session_evidence) there is no report.
--data-check builds the data check instead, from the two collector runs alone: what was checked over the
window, the sample report and how to add sessions. A content file is refused then.

The review writes every piece of text into a content file (references/report-content.md).
This script checks it with report_content.py, then places it in a copy of
report-template.html: the markup comes from the template, so the model never writes HTML.
Locally the chart data (END, CUBE, SCOPE, LIMITS) comes from the collector's all-history run
passed as --evidence, and the review schedule from the state folder's schedule.json (or
--schedule, a saved copy of schedule.py status). The state folder is --state-dir, else the folder
that holds reports/ when the report is saved there, else ~/.second-look. The same inputs always
give the same file.

Afterwards it runs the usual last steps: report_menu.py for a dated report in a folder of
reports, prerender.py locally, and check_report.py. --no-finish skips them. It exits 1 when
the content check or the design check fails. A local report that passes gets its entry in the
state folder's log.md (log_entry.py), one per report, so a review that stops here is still
followed up. Standard library only, no network calls.
"""
import argparse, datetime as dt, html, json, os, re, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_report  # noqa: E402
import log_entry  # noqa: E402
import report_content  # noqa: E402

SKILL_DIR = os.path.dirname(HERE)
DEFAULT_TEMPLATE = os.path.join(SKILL_DIR, "report-template.html")
DESIGN_SYSTEM = os.path.join(SKILL_DIR, "references", "design-system.md")
DATED = re.compile(r"^\d{4}-\d{2}-\d{2}\.html$")

CHIP_CLASS = {"Sure": "strong", "Likely": "sugg", "Hunch": "val"}
# the pill on a card brought back from the last review, beside its how-sure chip
CARRIED = f'<span class="pill ok carried">{report_content.CARRIED_PILL}</span> '
APP_NAMES = {"codex": "Codex", "claude-desktop": "Claude Code"}
# what {{habit}} shows when the mark gives no words of its own
HABIT_WORDS = {"briefed": "briefed starts", "corrections": "corrections", "restarts": "restarts",
               "rules-retyped": "rules retyped", "long-session": "long-session share",
               "checking": "output checking", "helper": "helper agent"}
# where each definition is kept: a row of the design system's "Habit terms" table, or a card in the template
HABIT_SOURCES = {"briefed": "Briefed starts", "corrections": "Corrections", "restarts": "Restarts",
                 "rules-retyped": "Rules retyped per week", "long-session": "Long-session share",
                 "checking": "def-checking-tools", "helper": "def-helper-last"}
FOLLOW_UP_HEADINGS = (("keep", "Keep doing these"), ("revise", "Try more"), ("drop", "You can stop these"))
CADENCE = {7: "every week", 14: "every two weeks", 28: "every four weeks"}
CHEV = ('<svg class="chev" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">'
        '<path d="M6 3l5 5-5 5"/></svg>')
FEEDBACK_LINK = ('<a class="feedback" id="report-issue" href="https://github.com/txz8096/second-look/issues/new" target="_blank" '
                 'rel="noopener" title="Report an issue on GitHub. Leave your prompts out of it.">Feedback</a>')


class FillError(Exception):
    pass


def earliest_cut(scope, cube):
    """A cut is the first day Second Look has for an app. The collector sets it from the logs on this
    computer; when history.json kept that app's weeks from before it, the cut moves to the first of them."""
    sources = []
    for src in scope.get("sources") or []:
        if isinstance(src, dict) and src.get("cut"):
            weeks = sorted(r["week"] for r in cube if r.get("source") == src.get("id") and (r.get("sessions") or 0) > 0
                           and dt.date.fromisoformat(r["week"]) + dt.timedelta(days=6) < dt.date.fromisoformat(src["cut"]))
            if weeks:
                src = {**src, "cut": weeks[0]}
        sources.append(src)
    return {**scope, "sources": sources}


def first_days(cube):
    """The first day with a session, for each app and in all, from the all-history cube: the earliest of a row's
    days, or its week's Monday when the row has none. The Overview's coverage line and the Habits page both start here."""
    apps = {}
    for r in cube:
        if not (r.get("sessions") or 0) > 0:
            continue
        days = [d["date"] for d in r.get("days") or [] if (d.get("sessions") or 0) > 0 and d.get("date")]
        first = min(days) if days else r.get("week")
        if first and (r.get("source") not in apps or first < apps[r["source"]]):
            apps[r.get("source")] = first
    return apps, (min(apps.values()) if apps else None)


def esc(text):
    return html.escape(text, quote=False)


def attr(text):
    return html.escape(text, quote=True)


def plain(text):
    """A text field without its marks, for attributes such as aria-label."""
    text = report_content.TERM_MARK.sub(lambda m: m[2] or HABIT_WORDS.get(m[1], m[1]), text)
    text = report_content.LINK_MARK.sub(lambda m: m[1], text)
    return text.replace("`", "")


def day(s):
    return dt.date.fromisoformat(s)


def nice(d, year=False):
    return f"{d:%b} {d.day}" + (f", {d.year}" if year else "")


# The note under "Skills to fix" when the table holds source updates. The template's own note covers a table
# where every row is confirmed wrong or broken.
FIX_NOTE_UPDATES = "These installed skills have a newer version at their source. None is confirmed wrong. Update them to stay current."
FIX_NOTE_BOTH = ("Second Look confirmed each of these gives wrong information, doesn’t work today or has an update at its source. "
                 "Fix the wrong ones first.")


def number_word(n):
    words = ["No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten"]
    return words[n] if n < len(words) else str(n)


def habit_definitions(template, design_system):
    """Each habit's fixed definition, word for word from the design system or the template's own card."""
    out = {}
    for habit, source in HABIT_SOURCES.items():
        if source.startswith("def-"):
            m = re.search(r'<span class="term-card" role="tooltip" id="%s">(.*?)</span>' % re.escape(source), template, re.S)
        else:
            m = re.search(r"^\| %s \| (.+?) \|$" % re.escape(source), design_system, re.M)
        if not m:
            raise FillError(f"can't find the definition of {habit} ({source})")
        out[habit] = m[1].strip()
    return out


class Report:
    def __init__(self, template, content, candidates, definitions, history=None, window=None, schedule=None):
        self.html = template
        self.c = content
        self.cand = candidates or {}
        self.defs = definitions
        self.history = history
        self.window = window
        self.schedule = schedule
        # shown as plain text, except a name the word check would flag: code style keeps that one out of the check
        self.plain_names = {n for n in check_report.recorded_projects(window) | check_report.recorded_projects(history)
                            if not check_report.lint_words(n)}
        self.local = content["review"]["platform"] == "local"
        self.used_ids = set(re.findall(r'\bid="([^"]+)"', template))
        self.terms_shown = set()  # (habit, section): one card per habit per section
        pre = (window or {}).get("preflight") or {}
        self.check_window = (pre["from"], pre["to"]) if content["overview"]["state"] == "no-sessions" else None

    # ---- editing the template: every edit names one place, and fails if it isn't there exactly once ----
    def sub(self, pattern, repl, flags=re.S, label=None):
        """Replace the one match of pattern. A string repl goes in as written (no backreferences); a function gets the match."""
        found = re.findall(pattern, self.html, flags)
        if len(found) != 1:
            raise FillError(f"the template has {len(found)} matches for {label or pattern}; expected 1")
        self.html = re.sub(pattern, lambda m: repl if isinstance(repl, str) else repl(m), self.html, count=1, flags=flags)

    def drop(self, pattern, label=None):
        self.sub(pattern, "", label=label)

    def sub_each(self, pattern, repl, count, flags=re.S, label=None):
        """Replace every match of pattern, which must match exactly count times."""
        found = len(re.findall(pattern, self.html, flags))
        if found != count:
            raise FillError(f"the template has {found} matches for {label or pattern}; expected {count}")
        self.html = re.sub(pattern, lambda m: repl if isinstance(repl, str) else repl(m), self.html, flags=flags)

    def new_id(self, base):
        base = re.sub(r"[^a-z0-9-]+", "-", base.lower()).strip("-") or "x"
        out, n = base, 2
        while out in self.used_ids:
            out, n = f"{base}-{n}", n + 1
        self.used_ids.add(out)
        return out

    # ---- text fields to markup ----
    def text(self, value, section):
        """A content text field as HTML: escaped, with the three marks turned into markup."""
        out, pos = [], 0
        mark = re.compile(r"%s|%s|`([^`]+)`" % (report_content.TERM_MARK.pattern, report_content.LINK_MARK.pattern))
        for m in mark.finditer(value):
            out.append(esc(value[pos:m.start()]))
            pos = m.end()
            if m.group(1) is not None:  # {{habit|words}}
                habit, words = m.group(1), m.group(2) or HABIT_WORDS[m.group(1)]
                out.append(self.term(habit, words, section))
            elif m.group(3) is not None:  # [text](target)
                target = m.group(4)
                ext = ' target="_blank" rel="noopener"' if target.startswith("https://") else ""
                out.append(f'<a href="{attr(target)}"{ext}>{esc(m.group(3))}</a>')
            elif m.group(5) in self.plain_names and section != "part3":  # the Skills page names skills, which can share a project's name
                out.append(esc(m.group(5)))
            else:
                out.append(f"<code>{esc(m.group(5))}</code>")
        out.append(esc(value[pos:]))
        return "".join(out)

    def term(self, habit, words, section):
        if (habit, section) in self.terms_shown:
            return esc(words)
        self.terms_shown.add((habit, section))
        tid = self.new_id(f"def-{habit}-{section}")
        return (f'<span class="term" tabindex="0" aria-describedby="{tid}">{esc(words)}'
                f'<span class="term-card" role="tooltip" id="{tid}">{self.defs[habit]}</span></span>')

    def lead_body(self, lb, section):
        return f"<strong>{self.text(lb['lead'], section)}</strong> {self.text(lb['body'], section)}"

    @staticmethod
    def app_name(rec):
        return rec["app_name"] if rec["app"] == "copy" else APP_NAMES[rec["app"]]

    def action_button(self, rec):
        label = "Copy prompt" if rec["app"] == "copy" else f"Open in {self.app_name(rec)}"
        return f'<div class="fix-actions" hidden><button type="button" class="fix-approve">{label}</button></div>'

    @staticmethod
    def prompt_fold(prompt, indent):
        return (f'{indent}<details class="nested try-prompt"><summary>{CHEV}<span>View prompt</span></summary>\n'
                f'{indent}  <div class="body"><div class="field"><button type="button" class="copy" hidden>Copy</button>\n'
                f'<pre>{esc(prompt)}</pre></div></div></details>')

    def inline(self, rec, sid, label, section):
        line = self.text(rec["line"], section)
        if rec.get("minutes") is not None:
            mins = f' ({rec["minutes"]}&nbsp;min)'
            line = line[:-1] + mins + "." if line.endswith(".") else line + mins
        return (f'<section class="try try-inline" id="{sid}" aria-label="{attr(label)}" data-app="{rec["app"]}" '
                f'data-app-name="{attr(self.app_name(rec))}">\n'
                f'          <div class="try-head"><div class="try-text">\n'
                f'            <p class="try-line">{line}</p>\n'
                f'            <p class="fix-status" role="status" aria-live="polite"></p>\n'
                f'          </div>{self.action_button(rec)}</div>\n'
                f'{self.prompt_fold(rec["prompt"], "          ")}\n'
                f'        </section>')

    # ---- pages ----
    def fill(self):
        self.app_bar()
        self.overview()
        self.recommendations()
        self.skills()
        self.habits()
        self.settings()
        self.data()
        return self.html

    def app_bar(self):
        d = day(self.c["review"]["date"])
        if self.c["overview"]["state"] == "no-sessions":
            menu = (f'<p class="report-pick"><span class="report-pick-t">Data check</span> <span class="report-date">'
                    f'{nice(d)}<span class="report-year">, {d.year}</span></span></p>')
            self.sub(r"<!-- report-menu -->.*?<!-- /report-menu -->", f"<!-- report-menu -->{menu}<!-- /report-menu -->", label="report menu")
            return
        if not self.local:
            menu = (f'<p class="report-pick"><span class="report-pick-t">Latest report</span> <span class="report-date">'
                    f'{nice(d)}<span class="report-year">, {d.year}</span></span></p>')
            self.sub(r"<!-- report-menu -->.*?<!-- /report-menu -->", f"<!-- report-menu -->{menu}<!-- /report-menu -->", label="report menu")
            # an artifact can't reach the feedback inbox: link to GitHub issues and drop the form
            self.sub(r'<button type="button" class="feedback" id="report-issue".*?</noscript>', FEEDBACK_LINK, label="feedback button")
            self.drop(r"<!-- feedback: [^\n]*-->\n<div class=\"fb\" id=\"fb\".*?\n</div>\n(?=\n<div class=\"shell\">)", label="feedback form")
        else:
            # report_menu.py fills the menu once the report is saved among the others; until then, a plain label
            menu = (f'<p class="report-pick"><span class="report-pick-t">Latest report</span> <span class="report-date">'
                    f'{nice(d)}<span class="report-year">, {d.year}</span></span></p>')
            self.sub(r"<!-- report-menu -->.*?<!-- /report-menu -->", f"<!-- report-menu -->{menu}<!-- /report-menu -->", label="report menu")

    def coverage_line(self):
        """The line under the Overview title: what the review read, where the charts end, when skills were checked."""
        review, o = self.c["review"], self.c["overview"]
        window = self.cand.get("review", {}).get("window")
        if not (isinstance(window, list) and len(window) == 2):
            raise FillError("the candidate record has no review.window, so the coverage line has no dates")
        start, end, today = day(window[0]), day(window[1]), day(review["date"])
        # apps kept nothing older than the first saved session, so the line starts there, as the Habits page does
        _, first_saved = first_days((self.history or {}).get("cube") or [])
        kept = o["state"] != "sampled" and first_saved and day(first_saved) > start
        if kept:
            start = day(first_saved)
        since = "" if review["first_review"] else ", since your last review"
        skills = self.c["skills"]["state"] in ("available", "none")
        if o["state"] == "sampled":
            year = start.year != end.year or end.year != today.year
            line = f"This review reads a sample of your claude.ai sessions from {nice(start, year)} to {nice(end, year)}{since}"
            line += f", and skills were checked on {nice(today, year)}." if skills else "."
        else:
            through = self.charts_end()
            dates = [start, today] + ([through] if through else [])
            year = len({d.year for d in dates}) > 1
            line = f"This review reads your sessions from {nice(start, year)} to {nice(today, year)}{since}."
            if kept:
                line += " Your apps kept nothing older."
            first = self.first_review()
            if first:
                # a first review of the most recent sessions: how many it read, and that older ones wait to be asked for
                line = (f"This review reads your most recent {first['sessions_read']:,} sessions, from {nice(start, year)} to {nice(today, year)}. "
                        f"About {first['older']['sessions']:,} older sessions from the past year weren’t read. "
                        "To add them, ask Second Look to “read my older sessions”.")
            if through:
                line += f" Charts and 4-week numbers run through {nice(through, year)}, the end of the last full week"
                line += f", and skills were checked on {nice(today, year)}." if skills else "."
            elif skills:
                line += f" Skills were checked on {nice(today, year)}."
        return line

    def first_review(self):
        """What a first review of the most recent sessions read and left, from the review-window run, or None."""
        for run in (self.window, self.history):
            first = (run or {}).get("first_review") or {}
            if first.get("staged") and isinstance(first.get("older"), dict):
                return first
        return None

    def charts_end(self):
        """The Sunday of END's week, or None when this report has no weekly history."""
        if not self.history or not self.history.get("last_complete_week"):
            return None
        return day(self.history["last_complete_week"]) + dt.timedelta(days=6)

    def overview(self):
        o = self.c["overview"]
        state = o["state"]
        self.sub(r'id="overview" data-history="full"', f'id="overview" data-history="{state}"')
        if state == "no-sessions":
            return self.data_check_overview()
        left_out = (" " + self.text(o["left_out"], "overview")) if o.get("left_out") else ""
        base = self.coverage_line()
        self.sub(r'<p class="def report-span">.*?</p>', f'<p class="def report-span">{esc(base)}{left_out}</p>', label="coverage line")
        self.sub(r'<p class="summary">.*?</p>', f'<p class="summary">{self.lead_body(o["summary"], "overview")}</p>', label="summary")

        if state == "sparse":
            self.drop(r'  <!-- No sessions in the review window: [^\n]*-->\n  <section class="icard checked-sources".*?</section>\n', label="checked sources")
            self.sub(r'(<div class="overview-sparse">\n  <section class="icard review-includes"[^>]*>\n    <div class="ri-head">.*?</div>\n)'
                     r'    <p>.*?</p>\n    <div class="ri-rows">.*?</div></div>\n    <p class="def">.*?</p>\n',
                     lambda m: m[1] + self.includes(o["includes"], "    "), label="sparse includes card")
        else:
            self.drop(r'<!-- Few sessions: [^\n]*-->\n<div class="overview-sparse">.*?\n</div>\n\n', label="sparse overview")
        if state == "sampled":
            self.sub(r'(<section class="icard review-includes overview-sampled"[^>]*>\n  <div class="ri-head">.*?</div>\n)'
                     r'  <p>.*?</p>\n  <div class="ri-rows">.*?</div></div>\n',
                     lambda m: m[1] + self.includes(o["includes"], "  "), label="sampled includes card")
        else:
            self.drop(r'<!-- claude.ai without an export: [^\n]*-->\n<section class="icard review-includes overview-sampled".*?\n</section>\n\n',
                      label="sampled overview")

        if o.get("follow_up"):
            self.sub(r'(<section id="last-cycle"[^>]*>\n  <h3 id="last-cycle-h">.*?</h3>\n)  <div class="last-groups">.*?\n  </div>\n(</section>)',
                     lambda m: m[1] + self.follow_up(o["follow_up"]) + m[2], label="follow-up")
        else:
            self.drop(r'<section id="last-cycle".*?</section>\n\n', label="follow-up")

        if state == "sparse":
            self.drop(r'  <section class="explore" aria-labelledby="explore-h">.*?</section>\n', label="explore")
        else:
            ex = o.get("explore") or {}
            for href, field in (("#part-2", "recommendations"), ("#part-3", "skills"), ("#part-1", "habits")):
                if field not in ex:
                    continue
                self.sub(r'(<a class="dest" href="%s"><span class="dest-text"><span class="dest-t">[^<]*(?:&amp;[^<]*)?</span><span class="dest-d">)[^<]*(</span>)' % href,
                         lambda m, t=ex[field]: m[1] + self.text(t, "overview") + m[2], label=f"explore row {href}")

    def data_check_overview(self):
        """No session in the review window: the Overview becomes the data check."""
        start, end = (day(d) for d in self.check_window)
        year = start.year != end.year
        self.sub(r'<h1>Report Overview</h1>', f'<h1>No new sessions for {nice(start, year)}–{nice(end, year)}</h1>', flags=0, label="title")
        self.drop(r'\n      <p class="def report-span">.*?</p>', label="coverage line")
        self.sub(r'<p class="summary">.*?</p>',
                 '<p class="summary"><strong>Second Look didn’t find any sessions in this period, so there’s no report this time.</strong> Below is what it checked, '
                 'a sample of what a report looks like, and how to add sessions from other apps.</p>', label="summary")
        self.sub(r'<a href="#overview" data-page="overview">Overview</a>', '<a href="#overview" data-page="overview">Data check</a>', flags=0,
                 label="Overview link")
        self.drop(r'  <section class="icard review-includes" aria-labelledby="review-includes-h">.*?</section>\n', label="sparse includes card")
        self.drop(r'<!-- claude.ai without an export: [^\n]*-->\n<section class="icard review-includes overview-sampled".*?\n</section>\n\n',
                  label="sampled overview")
        self.drop(r'<section id="last-cycle".*?</section>\n\n', label="follow-up")
        self.drop(r'  <section class="explore" aria-labelledby="explore-h">.*?</section>\n', label="explore")

    def includes(self, inc, indent):
        rows = "".join(f'<div class="ri-row"><span>{esc(r["kind"])}</span><span>{r["sessions"]} session{"" if r["sessions"] == 1 else "s"}</span></div>'
                       for r in inc["rows"])
        out = f'{indent}<p>{self.text(inc["line"], "overview")}</p>\n{indent}<div class="ri-rows">{rows}</div>\n'
        if inc.get("note"):
            out += f'{indent}<p class="def">{self.text(inc["note"], "overview")}</p>\n'
        return out

    def follow_up(self, follow):
        groups = []
        for key, heading in FOLLOW_UP_HEADINGS:
            items = follow.get(key) or []
            if not items:
                continue
            rows = "".join(
                f'\n      <details class="last-fix"><summary><svg class="chev" viewBox="0 0 16 16" fill="none" stroke="currentColor" '
                f'stroke-width="2" aria-hidden="true"><path d="M6 3l5 5-5 5"/></svg><span class="sum-main"><span class="fix-name">{self.text(i["name"], "last")}</span>'
                f'<span class="fix-result">{self.text(i["result"], "last")}</span></span></summary>\n'
                f'        <p>{self.text(i["detail"], "last")}{self.see_card(i.get("card"))}</p></details>' for i in items)
            groups.append(f'    <div class="last-group">\n      <h4>{heading}</h4>{rows}\n    </div>\n')
        return '  <div class="last-groups">\n' + "".join(groups) + "  </div>\n"

    def see_card(self, cid):
        """A recommendation brought back as a card links to it from its row under Try more."""
        if not cid:
            return ""
        ids = [k["id"] for k in self.c["recommendations"]["cards"]]
        return f' <a href="#{attr(cid)}">See card {ids.index(cid) + 1}</a>'

    def recommendations(self):
        r = self.c["recommendations"]
        state = r["state"]
        self.sub(r'id="part-2" data-findings-state="available"', f'id="part-2" data-findings-state="{state}"')
        head = r'    <p class="headline"><strong>Most of these fix.*?</p>\n'
        if state == "available":
            self.sub(head, f'    <p class="headline">{self.lead_body(r["headline"], "part2")}</p>\n', label="recommendations headline")
        else:
            self.drop(head, label="recommendations headline")
        cards = "".join(self.card(i + 1, card) for i, card in enumerate(r["cards"]))
        self.sub(r'\n  <article id="p-rules".*?</article>\n\n(?=  <section class="explore briefs-more")', "\n" + cards, label="sample cards")

        more = r.get("more_to_act_on") or []
        if more:
            self.sub(r'(<section class="explore briefs-more" aria-labelledby="briefs-more-h") hidden>', lambda m: m[1] + ">", label="more to act on")
            rows = {"fix_first": "#fix-first", "schedule": "#review-schedule", "more_sessions": "#scope-details"}
            for key, href in rows.items():
                if key not in more:
                    self.drop(r'      <a class="dest" href="%s">.*?</a>\n(?=.*?</section>\n\n  <div class="briefs-empty">)' % href,
                              label=f"more to act on row {href}")
            if "fix_first" in more:
                self.sub(r'(<a class="dest" href="#fix-first"><span class="dest-text"><span class="dest-t">Skills to fix</span><span class="dest-d">)[^<]*',
                         lambda m: m[1] + self.fix_summary(), label="skills to fix row")
        else:
            self.drop(r'  <section class="explore briefs-more".*?</section>\n\n', label="more to act on")

        if state == "none":
            note = r.get("none_note")
            keep = self.c["overview"]["state"] != "sampled"
            parts = ([self.text(note, "part2")] if note else []) + (["Your trends and usage are still in the report."] if keep else [])
            self.sub(r'<p class="def">Your trends and usage are still in the report.</p>',
                     f'<p class="def">{" ".join(parts)}</p>' if parts else "", label="no-recommendation note")

    def card(self, rank, card):
        short = card["id"][2:]
        # the first card's terms are the page's; a later card that names the same habit gets its own card
        sec = "part2" if rank == 1 else short
        ev = card["evidence"]
        evidence = self.text(ev["text"], sec)
        if ev.get("quote"):
            quotes = ev["quote"] if isinstance(ev["quote"], list) else [ev["quote"]]
            evidence += "".join(f'\n    <blockquote>“{esc(q)}”</blockquote>' for q in quotes)
            if ev.get("quote_note"):
                evidence += f'\n    <p class="def">{self.text(ev["quote_note"], sec)}</p>'
        ev_fold = (f'<details class="nested ic-evidence"><summary>{CHEV}<span>Evidence</span></summary>\n'
                   f'      <div class="body"><div class="ic-ev">{evidence}</div></div>\n    </details>')
        rc = card.get("rule_comparison")
        if rc:
            cell = {"yes": "✓", "no": "—", "unknown": "?"}
            head = "".join(f"<th>{esc(a)}</th>" for a in rc["apps"])
            body = "".join(f'\n            <tr><td>{esc(row["rule"])}</td>' + "".join(f"<td>{cell[h]}</td>" for h in row["has"]) + "</tr>"
                           for row in rc["rows"])
            folds = ('    <div class="ic-disclosures">\n      ' + ev_fold.replace("\n", "\n  ") + '\n'
                     f'      <details class="nested ic-rule-comparison"><summary>{CHEV}<span>Which apps have which rules</span></summary>\n'
                     f'        <div class="body"><div class="tbl"><table>\n'
                     f'          <thead><tr><th>Rule</th>{head}</tr></thead>\n          <tbody>{body}\n          </tbody></table></div></div></details>\n'
                     '    </div>\n')
        else:
            folds = "    " + ev_fold + "\n"

        rec = card["recommendation"]
        saves = rec["saves"] or {}
        if not saves:
            saves_html = None  # the retro card shows no saving
        elif saves.get("how"):
            sid = self.new_id(f"saves-{short}")
            saves_html = (f'<span class="term" tabindex="0" aria-describedby="{sid}">{self.text(saves["text"], sec)}'
                          f'<span class="term-card" role="tooltip" id="{sid}"><span class="card-h">How this is estimated</span>'
                          f'<span class="saves-how">{self.text(saves["how"], sec)}</span></span></span>')
        else:
            saves_html = self.text(saves["text"], sec)
        table = ""
        if rec.get("table"):
            t = rec["table"]
            table = ('      <div class="tbl"><table class="unlabeled">\n        <thead><tr>' + "".join(f"<th>{esc(h)}</th>" for h in t["head"])
                     + "</tr></thead>\n        <tbody>\n" + "".join("          <tr>" + "".join(f"<td>{self.text(c, sec)}</td>" for c in row) + "</tr>\n"
                                                              for row in t["rows"])
                     + "        </tbody>\n      </table></div>\n")
        try_id = self.new_id(f"try-{short}")
        return (f'  <article id="{card["id"]}" class="icard">\n'
                f'    <div class="ic-head"><span class="rank">{rank}</span><h3>{self.text(card["title"], sec)}</h3>\n'
                f'      <p class="ic-tags"><span class="conf {CHIP_CLASS[card["sure"]]}">{card["sure"]}</span> {CARRIED if card.get("from_last_review") else ""}{esc(", ".join(card["apps"]))}</p></div>\n'
                f'    <p class="ic-summary">{self.text(card["summary"], sec)}</p>\n'
                f'{folds}'
                f'    <section class="try" id="{try_id}" aria-labelledby="{try_id}-h" data-app="{rec["app"]}" data-app-name="{attr(self.app_name(rec))}">\n'
                f'      <div class="try-head"><div class="try-text">\n'
                f'        <h4 id="{try_id}-h">{self.text(rec["action"], sec)}</h4>\n'
                + (f'        <p class="try-saves">{saves_html}</p>\n' if saves_html is not None else '') +
                f'        <p class="fix-status" role="status" aria-live="polite"></p>\n'
                f'      </div>{self.action_button(rec)}</div>\n'
                f'{table}'
                f'{self.prompt_fold(rec["prompt"], "      ")}\n'
                f'    </section>\n'
                f'  </article>\n\n')

    def skills(self):
        s = self.c["skills"]
        state = s["state"]
        self.sub(r'id="part-3" data-skills-state="available"', f'id="part-3" data-skills-state="{state}"')
        head = r'    <p class="headline"><strong>Five skills give wrong information today.*?</p>\n'
        if s.get("headline"):
            self.sub(head, f'    <p class="headline">{self.lead_body(s["headline"], "part3")}</p>\n', label="skills headline")
        else:
            self.drop(head, label="skills headline")
        meta = " ".join(self.text(t, "part3") for t in (s.get("state_note"), s.get("scan_line")) if t)
        self.sub(r'    <p class="part-meta">.*?</p>\n', f'    <p class="part-meta">{meta}</p>\n' if meta else "", label="skills scan line")

        fix = s.get("fix") or []
        if fix:
            wrong, updates = self.fix_counts()
            if updates:
                self.sub(r'(<div class="sec-head"><h3>Skills to fix</h3><p class="sec-note">)[^<]*',
                         lambda m: m[1] + (FIX_NOTE_BOTH if wrong else FIX_NOTE_UPDATES), label="skills to fix note")
            rows = "".join(self.fix_row(row) for row in fix)
            self.sub(r'(<section id="fix-first">.*?<tbody>\n).*?(      </tbody></table></div>\n  </section>)', lambda m: m[1] + rows + m[2],
                     label="skills to fix rows")
        else:
            self.drop(r'  <section id="fix-first">.*?</section>\n\n', label="skills to fix")
        look = s.get("look") or []
        if look:
            rows = "".join(self.look_row(i, row) for i, row in enumerate(look))
            self.sub(r'(<h3>Worth a look</h3>.*?<tbody>\n).*?(      </tbody></table></div>\n  </section>)', lambda m: m[1] + rows + m[2],
                     label="worth a look rows")
        else:
            self.drop(r'  <section>\n    <div class="sec-head"><h3>Worth a look</h3>.*?</section>\n\n', label="worth a look")
        # nothing to fix or watch: one card shows what a fix looks like in the sample report
        if state == "available" and not fix and not look:
            self.sub(r'<div class="dests skills-clear" hidden>', '<div class="dests skills-clear">', label="sample fix card")
        else:
            self.drop(r'  <div class="dests skills-clear" hidden>.*?</div>\n\n', label="sample fix card")
        if self.c["recommendations"]["state"] != "available":
            self.drop(r'    <a href="#part-2">See repeat work you could save as a skill →</a>\n', label="repeat work link")

    def fix_counts(self):
        """Skills in "Skills to fix", split in two: confirmed wrong or broken, and only behind their source.
        A row marked "update" holds installed skills whose only issue is a source update; a skill that
        also has a row of its own counts as wrong."""
        rows = self.c["skills"].get("fix") or []
        wrong = {s for row in rows if not row.get("update") for s in row["skills"]}
        updates = {s for row in rows if row.get("update") for s in row["skills"]} - wrong
        return len(wrong), len(updates)

    def fix_summary(self):
        """The "Skills to fix" line in "More to act on": what the rows are, never more than they are."""
        wrong, updates = self.fix_counts()
        broken = (f"{number_word(wrong)} skill{'' if wrong == 1 else 's'} give{'s' if wrong == 1 else ''} wrong information "
                  f"or {'doesn’t' if wrong == 1 else 'don’t'} work")
        behind = f"{number_word(updates)} installed skill{' has an update' if updates == 1 else 's have updates'}"
        if not updates:
            return broken + "."
        if not wrong:
            return f"{behind} at {'its' if updates == 1 else 'their'} source."
        return f"{broken}, and {behind[0].lower() + behind[1:]}."

    def fix_row(self, row):
        why = f'<span class="def">{self.text(row["why"], "part3")}</span>' if row.get("why") else ""
        fix = row["fix"]
        if "card" in fix:
            line = self.text(fix["line"], "part3")
            cell = line if "<a " in line else f'<a href="#{attr(fix["card"])}">{line}</a>'
        else:
            name = plain(row["name"])
            cell = self.inline(fix, self.new_id(f"fix-{name}"), f"Fix: {name}", "part3")
        mark = " data-update" if row.get("update") else ""
        return f'        <tr{mark}><td><b>{esc(row["name"])}</b> {self.text(row["issue"], "part3")}{why}</td><td>{cell}</td></tr>\n'

    def look_row(self, i, row):
        nxt = row["next"]
        if isinstance(nxt, str):
            cell = self.text(nxt, "part3")
        else:
            cell = self.inline(nxt, self.new_id(f"look-{i + 1}"), f"Next step: {plain(row['issue'])}", "part3")
        return (f'        <tr><td>{self.text(row["issue"], "part3")}</td><td>{self.text(row["why"], "part3")}</td>'
                f'<td><span class="conf {CHIP_CLASS[row["sure"]]}">{row["sure"]}</span></td><td>{cell}</td></tr>\n')

    def habits(self):
        h = self.c["habits"]
        auto = h.get("automate") or []
        if auto:
            rows = "".join(
                f'    <div class="auto-row"><span class="ask">“{esc(a["ask"])}”</span><span class="count">{esc(a["count"])}</span>'
                f'{self.inline(a["recommendation"], self.new_id(f"auto-{i + 1}"), "Automate: " + a["ask"], "part1")}</div>\n'
                for i, a in enumerate(auto))
            self.sub(r'(  <div class="auto-next" id="automate-next">\n    <h3>What you could automate next</h3>\n).*?(  </div>\n\n  <div class="split">)',
                     lambda m: m[1] + rows + m[2], label="automate rows")
        else:
            self.drop(r'  <!-- What you could automate next: [^\n]*-->\n  <div class="auto-next" id="automate-next">.*?\n  </div>\n\n(?=  <div class="split">)',
                      label="automate block")
        # the charts draw a note as plain text, so its marks become their words here
        notes = h.get("notes") or {}
        body = ",\n".join(f"    {json.dumps(k)}: {js({'lead': plain(v['lead']), 'body': plain(v['body'])})}" for k, v in notes.items())
        self.sub(r"const HABIT_NOTES = \{.*?\n  \};", "const HABIT_NOTES = {" + (f"\n{body}\n  " if body else "") + "};", label="HABIT_NOTES")
        self.sub(r"const MILESTONES = [^\n]*;", f"const MILESTONES = {js(h.get('milestones') or [])};", flags=0, label="MILESTONES")
        self.sub(r"const LIMIT_RECS = [^\n]*;", f"const LIMIT_RECS = {js(h.get('limit_recs') or {})};", flags=0, label="LIMIT_RECS")

    def settings(self):
        if self.local:
            sched = self.local_schedule()
        else:
            sched = self.c["settings"].get("schedule")
            if sched is None:
                self.drop(r'  <section class="icard" id="review-schedule".*?\n  </section>\n(?=  <section class="icard" id="scope-details")',
                          label="review schedule")
            elif sched["state"] == "off":
                sched = {"state": "off", "runners": [sched["runner"]] if sched.get("runner") else []}
        # The Review schedule in Settings, and the same suggestion at the end of Recommendations and Skills.
        # The suggestion appears in all three places only while reviews are off.
        ends = 2
        if sched and sched["state"] == "on":
            manage = f'\n    <p class="def">{self.text(sched["how_to_manage"], "settings")}</p>' if sched.get("how_to_manage") else ""
            self.sub(r'    <p id="sample-schedule-summary" aria-live="polite">.*?</p>\n    <div class="schedule-fields">.*?</div>\n',
                     f'    <p id="schedule-summary">{self.text(sched["summary"], "settings")}</p>{manage}\n', label="schedule summary")
            self.drop(r'    <!-- No schedule: [^\n]*-->\n    <div class="schedule-off" hidden>.*?\n    </div>\n(?=  </section>)', label="schedule off block")
        if not sched or sched["state"] == "on":
            self.sub_each(r'  <!-- No schedule: [^\n]*-->\n  <section class="schedule-end".*?\n  </section>\n', "", ends, label="page-end schedule suggestions")
        else:
            self.drop(r'    <p id="sample-schedule-summary" aria-live="polite">.*?</p>\n    <div class="schedule-fields">.*?</div>\n', label="schedule controls")
            self.sub(r'    <!-- No schedule: [^\n]*-->\n    <div class="schedule-off" hidden>', '    <div class="schedule-off">', label="schedule off block")
            self.sub_each(r'  <!-- No schedule: [^\n]*-->\n  (<section class="schedule-end"[^>\n]*) hidden>', lambda m: "  " + m[1] + ">", ends,
                          label="page-end schedule suggestions")
            runners = sched["runners"]
            if not runners:
                self.sub_each(r'( *)<section class="try try-schedule".*?\n\1</section>\n',
                              lambda m: m[1] + "<p>Ask your assistant to set up a recurring Second Look review.</p>\n", 1 + ends, label="schedule suggestion")
            else:
                first = runners[0]
                name = APP_NAMES[first]
                self.sub_each(r'(<section class="try try-schedule"[^>\n]*? )data-app="codex" data-app-name="Codex">',
                              lambda m: m[1] + f'data-app="{first}" data-app-name="{name}">', 1 + ends, flags=0, label="schedule app")
                self.sub_each(r'(<select class="schedule-runner">\n)(( *)<option .*?)(\n *</select>)',
                              lambda m: m[1] + "\n".join(f'{m[3]}<option value="{r}"{" selected" if r == first else ""}>{APP_NAMES[r]}</option>' for r in runners) + m[4],
                              1 + ends, label="schedule runners")
                self.sub_each(r'(<div class="schedule-act">\n *<div class="fix-actions" hidden><button type="button" class="fix-approve">)Open in Codex',
                              lambda m: m[1] + f"Open in {name}", 1 + ends, label="schedule button")
                self.html = self.html.replace('<span class="schedule-app">Codex</span>', f'<span class="schedule-app">{name}</span>')

        if not self.local:
            self.sub(r'(<section class="icard" id="review-log" aria-labelledby="review-log-title") hidden>', lambda m: m[1] + ">", label="review log")
            self.sub(r'(<section class="icard" id="review-log".*?<div class="body"><pre>)(</pre>)',
                     lambda m: m[1] + esc(self.c["notes_for_next_review"]) + m[2], label="review log notes")

    def local_schedule(self):
        s = self.schedule or {}
        if s.get("enabled"):
            days = s.get("every_days") or 14
            cadence = CADENCE.get(days, f"every {days} days")
            due = s.get("next_due")
            method = s.get("method")
            if method == "notify":
                summary = f"You get a reminder {cadence}."
                nxt = f" Next reminder {nice(day(due))}." if due else ""
            else:
                where = (f"as a scheduled task in {s['app']}" if method == "app" and s.get("app")
                         else f"in the background with {APP_NAMES.get('claude-desktop' if s.get('agent') == 'claude' else 'codex')}"
                         if method == "headless" else "")
                summary = f"Reviews run {cadence}{(' ' + where) if where else ''}."
                nxt = f" Next review {nice(day(due))}." if due else ""
            return {"state": "on", "summary": summary[0].upper() + summary[1:] + nxt,
                    "how_to_manage": "To change or stop them, ask your assistant to change your Second Look review schedule."}
        return {"state": "off", "runners": self.runners()}

    def runners(self):
        """Codex and Claude Code, whichever this review read, most sessions first."""
        counts = {}
        # the review-window run lists its sessions by app: {"claude_code": "<id> <id> ...", "codex": "..."}
        for src, ids in ((self.window or {}).get("session_ids") or {}).items():
            key = {"codex": "codex", "claude_code": "claude-desktop"}.get(src)
            if key and str(ids).split():
                counts[key] = len(str(ids).split())
        if not counts:
            app = self.cand.get("review", {}).get("app")
            key = {"Codex": "codex", "Claude Code": "claude-desktop"}.get(app)
            if key:
                counts[key] = 1
        return sorted(counts, key=lambda k: (-counts[k], k))

    def data(self):
        h = self.history or {}
        if self.local and not h.get("cube") and h.get("cube") != []:
            raise FillError("pass the collector's all-history run as --evidence; the charts need its cube")
        end = h.get("last_complete_week")
        if end:
            self.sub(r'const END = "[^"]*";', f'const END = "{end}";', flags=0, label="END")
        self.sub(r"const CUBE = sampleCube\(\);", f"const CUBE = {js(h.get('cube') or [])};", flags=0, label="CUBE")
        scope = h.get("scope") if self.local else {"retention_days": None, "sources": self.c["habits"].get("scope") or []}
        if scope is None:
            raise FillError("the all-history run has no scope; run collect.py with --all-history")
        scope = earliest_cut(scope, h.get("cube") or [])
        apps, first_saved = first_days(h.get("cube") or [])
        # set from this cube each time, never kept from an earlier fill
        scope = {k: v for k, v in scope.items() if k != "first_day"}
        sources = [{k: v for k, v in src.items() if k != "first_session"} if isinstance(src, dict) else src for src in scope.get("sources") or []]
        if first_saved:
            scope = {"first_day": first_saved, **scope}
        scope["sources"] = [{**src, "first_session": apps[src["id"]]} if isinstance(src, dict) and src.get("id") in apps else src
                            for src in sources]
        first = self.first_review()
        if first and scope.get("first_review"):   # one count on the page: the review-window run's
            scope = {**scope, "first_review": {**scope["first_review"], "sessions_read": first["sessions_read"]}}
        self.sub(r"const SCOPE = \{.*?\]\};", f"const SCOPE = {js(scope)};", label="SCOPE")
        # the collector's numbers for "since your last report"; without them the page shows its overview alone
        since = h.get("since_last_report") if self.local else None
        self.sub(r"const SINCE = [^\n]*;", f"const SINCE = {js(since or {'status': 'unavailable'})};", flags=0, label="SINCE")
        limits = h.get("limits") if self.local else None
        self.sub(r"const LIMITS = sampleLimits\(\);", f"const LIMITS = {js(limits)};", flags=0, label="LIMITS")
        if self.check_window:
            self.sub(r"const CHECK_WINDOW = null;", f"const CHECK_WINDOW = {js(list(self.check_window))};", flags=0, label="CHECK_WINDOW")


def js(value):
    """A JSON value safe inside a <script> block."""
    return json.dumps(value, ensure_ascii=False).replace("</", "<\\/")


def build(content, candidates, template, history=None, window=None, schedule=None, design_system=None):
    if design_system is None:
        with open(DESIGN_SYSTEM, encoding="utf-8") as f:
            design_system = f.read()
    return Report(template, content, candidates, habit_definitions(template, design_system), history, window, schedule).fill()


def data_check_content(window):
    """The data check has no findings: its content is fixed, and its dates come from the review-window run."""
    pre = (window or {}).get("preflight") or {}
    if pre.get("status") != "no_session_evidence":
        raise FillError("the review-window run found sessions, so build a report, not a data check")
    if not (pre.get("from") and pre.get("to")):
        raise FillError("the review-window run's preflight has no from and to dates")
    return {"review": {"platform": "local", "date": pre["to"], "first_review": True},
            "overview": {"state": "no-sessions"},
            "recommendations": {"state": "sparse", "cards": []},
            "skills": {"state": "not_included"},
            "habits": {}, "settings": {}}


def split_evidence(paths):
    """(review-window run, all-history run) from the --evidence files, told apart by the history run's cube."""
    window = history = None
    for p in paths:
        with open(p, encoding="utf-8") as f:
            data = json.load(f)
        if "cube" in data:
            history = data
        else:
            window = data
    return window, history


def state_dir(out, given=None):
    """The Second Look folder whose schedule the report describes."""
    if given:
        return os.path.abspath(os.path.expanduser(given))
    folder = os.path.dirname(os.path.abspath(out))
    if os.path.basename(folder) == "reports":
        return os.path.dirname(folder)
    return os.path.join(os.path.expanduser("~"), ".second-look")


def load_schedule(path, state):
    if path:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    import schedule
    schedule.DIR, schedule.STATE = state, os.path.join(state, "schedule.json")
    return schedule.status(schedule.load())


def save_drafts(out, content, candidates):
    """Keep the content file and candidate record beside a report saved in reports/.

    The next review reads them there. An app that asks before its file tool writes to
    ~/.second-look can draft them in its own folder, and this build files them.
    """
    folder = os.path.dirname(os.path.abspath(out))
    if os.path.basename(folder) != "reports":
        return
    name = os.path.splitext(os.path.basename(out))[0]
    for draft, kind in ((content, "content"), (candidates, "candidates")):
        saved = os.path.join(folder, f"{name}.{kind}.json")
        if os.path.realpath(draft) != os.path.realpath(saved):
            shutil.copyfile(draft, saved)
            print(f"Saved {saved}")


def finish(out, args, local):
    """report_menu, prerender and the design check, as SKILL.md runs them after a hand-filled report."""
    py = sys.executable
    if local and DATED.match(os.path.basename(out)):
        subprocess.run([py, os.path.join(HERE, "report_menu.py"), out], check=False)
    if local:
        r = subprocess.run([py, os.path.join(HERE, "prerender.py"), out])
        if r.returncode:
            return r.returncode
    cmd = [py, os.path.join(HERE, "check_report.py"), out, "--template", args.template]
    cmd += ["--data-check"] if args.data_check else ["--candidates", args.candidates]
    for e in args.evidence:
        cmd += ["--evidence", e]
    return subprocess.run(cmd).returncode


def save_log(out, content, candidates, window, given):
    """The report passed: leave its Log entry. A log that can't be written never fails the report."""
    state = log_entry.state_dir(out, given)
    if not state:
        print("No Log entry saved: the report isn't in a Second Look reports/ folder. Pass --state-dir to save one.")
        return
    try:
        unfinished = log_entry.save_build(content, candidates, out, state, window)
    except OSError as e:
        print(f"Couldn't save the Log entry in {os.path.join(state, 'log.md')}: {e}")
        return
    print(f"Saved a short Log entry in {os.path.join(state, 'log.md')}. Finish it with log_entry.py (SKILL.md, \"Log\")."
          if unfinished else f"The Log already has this report's full entry: {os.path.join(state, 'log.md')}")


def main():
    ap = argparse.ArgumentParser(description="Build a Second Look report from its content file.")
    ap.add_argument("content", nargs="?", help="the review's content file; leave it out with --data-check")
    ap.add_argument("--candidates", help="the review's candidate record; required unless --data-check")
    ap.add_argument("--data-check", action="store_true",
                    help="the review-window run found no session: build the data check from the two collector runs, with no content file")
    ap.add_argument("--evidence", action="append", default=[], metavar="COLLECT_JSON",
                    help="collect.py output saved with --out: the review-window run and the all-history run. Locally the "
                         "all-history run is required, since the charts come from it")
    ap.add_argument("--out", required=True, help="where to write the report")
    ap.add_argument("--template", default=DEFAULT_TEMPLATE)
    ap.add_argument("--schedule", help="schedule.py status output saved as JSON; by default it's read from the state folder")
    ap.add_argument("--state-dir", help="the Second Look folder that holds schedule.json; by default the folder above "
                                        "reports/ when --out is saved there, else ~/.second-look")
    ap.add_argument("--no-finish", action="store_true", help="write the report and skip the menu, prerender and design check")
    a = ap.parse_args()

    window, history = split_evidence(a.evidence)
    no_sessions = ((window or {}).get("preflight") or {}).get("status") == "no_session_evidence"
    if a.data_check:
        if a.content or a.candidates:
            sys.exit("A data check has no content file or candidate record: leave them out with --data-check.")
        try:
            content, candidates = data_check_content(window), {}
        except FillError as e:
            sys.exit(f"Couldn't build the data check: {e}")
    else:
        if not (a.content and a.candidates):
            sys.exit("Pass the content file and --candidates, or --data-check when the review window has no session.")
        if no_sessions:
            sys.exit("The review-window run found no session (preflight status no_session_evidence), so there is no report. "
                     "Build the data check instead: fill_report.py --data-check --evidence <window run> --evidence <all-history run> --out <file>.")
        with open(a.content, encoding="utf-8") as f:
            content = json.load(f)
        with open(a.candidates, encoding="utf-8") as f:
            candidates = json.load(f)
        problems = report_content.validate(content, candidates)
        if problems:
            print("Content check failed:")
            for p in problems:
                print("- " + p)
            sys.exit(1)
    local = content["review"]["platform"] == "local"
    if local and history is None:
        sys.exit("Pass the collector's all-history run as --evidence: the charts and the coverage line come from it.")
    with open(a.template, encoding="utf-8") as f:
        template = f.read()
    try:
        out = build(content, candidates, template, history, window, load_schedule(a.schedule, state_dir(a.out, a.state_dir)) if local else None)
    except FillError as e:
        sys.exit(f"Couldn't fill the template: {e}")
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(out)
    print(f"Wrote {a.out}")
    if local and not a.data_check:
        save_drafts(a.out, a.content, a.candidates)
    if not a.no_finish:
        failed = finish(a.out, a, local)
        if not failed and local and not a.data_check:
            save_log(a.out, content, candidates, window, a.state_dir)
        sys.exit(failed)


if __name__ == "__main__":
    main()
