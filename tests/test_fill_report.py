"""fill_report.py places a content file in the report template.

The round trip fills the template's own sample, written as content, and expects the template
back, region by region. The other tests cover each report state, the text marks and the
command line.
"""
import copy, json, os, re, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "plugins/second-look/skills/second-look"
sys.path.insert(0, str(SKILL / "scripts"))
import fill_report  # noqa: E402

TEMPLATE = (SKILL / "report-template.html").read_text()
SAMPLE = json.loads((ROOT / "tests/fixtures/sample-report.content.json").read_text())
CANDIDATES = json.loads((ROOT / "tests/fixtures/sample-candidates.json").read_text())
WINDOW = json.loads((ROOT / "tests/fixtures/sample-collector.json").read_text())
SCHEDULE_ON = {"enabled": True, "every_days": 14, "method": "app", "app": "Codex", "agent": None,
               "last_review": "2026-11-29", "next_due": "2026-12-13", "unopened_report": None}
SCHEDULE_OFF = {"enabled": False, "every_days": 14, "method": None, "app": None, "agent": None,
                "last_review": "2026-11-29", "next_due": None, "unopened_report": None}
# a small all-history run for the state tests; the round trip uses the template's own sample data
HISTORY = {"preflight": {"status": "ready", "from": "2026-11-02", "to": "2026-11-29", "all_history": True}, "session_ids": {},
           "last_complete_week": "2026-11-23", "cube": [], "scope": {"retention_days": 30, "sources": [{"id": "codex", "state": "logs"}]},
           "limits": None}
FILL = SKILL / "scripts/fill_report.py"


def sample():
    return copy.deepcopy(SAMPLE)


def build(content, history=HISTORY, schedule=SCHEDULE_ON, candidates=CANDIDATES, window=WINDOW):
    return fill_report.build(content, candidates, TEMPLATE, history, window, schedule)


def region(html, start, end):
    a = html.index(start)
    return html[a:html.index(end, a)]


def norm(markup):
    """Markup with ids and whitespace evened out, so two fills compare by what the reader gets."""
    markup = re.sub(r'\s(?:id|aria-describedby|aria-labelledby|aria-label)="[^"]*"', "", markup)
    return re.sub(r"\s+", " ", re.sub(r">\s+<", "><", markup)).strip()


def script_value(html, name):
    m = re.search(r"const %s = (.*?);\n" % name, html, re.S)
    return m[1]


def first_review(c):
    c["review"]["first_review"] = True
    c["overview"]["follow_up"] = None
    for card in c["recommendations"]["cards"]:
        card.pop("from_last_review", None)
    return c


def no_cards(c, state, cands):
    c["recommendations"].update(state=state, cards=[], more_to_act_on=[], headline=None)
    if c["overview"]["follow_up"]:
        c["overview"]["follow_up"]["revise"] = []  # a recommendation to try more would come back as a card
    c["habits"]["limit_recs"] = {}
    c["skills"]["fix"] = [row for row in c["skills"]["fix"] if "card" not in row["fix"]]
    for row in c["skills"]["fix"]:
        row["why"] = None
    cands["candidates"] = [x for x in cands["candidates"] if x["decision"] != "kept"]
    return c


def two_cards(c):
    """The first new card and the one from the last review, which "Try more" links to."""
    cards = c["recommendations"]["cards"]
    c["recommendations"]["cards"] = cards[:1] + [k for k in cards if k.get("from_last_review")]
    return c


def claude_ai(c):
    c["review"]["platform"] = "claude_ai"
    c["overview"]["state"] = "sampled"
    del c["overview"]["explore"]["habits"]
    c["overview"]["includes"] = {"line": "24 sessions sampled from claude.ai · Mar 31–Dec 3",
                                 "rows": [{"kind": "Writing", "sessions": 9}, {"kind": "Research", "sessions": 1}], "note": None}
    c["habits"].update(automate=[], limit_recs={}, scope=[{"id": "claude_ai", "state": "sampled", "sessions": 24, "from": "2026-03-31", "to": "2026-12-03"}])
    c["settings"] = {"schedule": None}
    c["notes_for_next_review"] = "# Second Look profile\ncadence: not set <none>"
    return c


class RoundTrip(unittest.TestCase):
    """The sample content, with the template's own chart data, fills back into the template."""

    @classmethod
    def setUpClass(cls):
        if not shutil.which("node"):
            raise unittest.SkipTest("node isn't installed; tests/sample-history.mjs needs it")
        cls.tmp = tempfile.mkdtemp()
        path = Path(cls.tmp) / "history.json"
        subprocess.run(["node", str(ROOT / "tests/sample-history.mjs"), str(path)], check=True)
        cls.history = json.loads(path.read_text())
        cls.out = build(sample(), cls.history)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def same(self, start, end, template=TEMPLATE):
        self.assertEqual(norm(region(self.out, start, end)), norm(region(template, start, end)))

    def test_overview(self):
        self.same('<p class="def report-span">', "</p>")
        self.same('<p class="summary">', "</p>")
        self.same('<section id="last-cycle"', "</section>")
        self.same('<section class="explore" aria-labelledby="explore-h">', "</section>")

    def test_cards(self):
        # the one allowed difference: the template marks p-trust's "Likely" with the Hunch color; content maps chips one way
        template = TEMPLATE.replace('<span class="conf val">Likely</span>', '<span class="conf sugg">Likely</span>')
        self.same('<p class="headline"><strong>Most of these', "</p>")
        for card in SAMPLE["recommendations"]["cards"]:
            self.same(f'<article id="{card["id"]}"', "</article>", template)

    def test_skills(self):
        self.same('<p class="headline"><strong>Five skills', "</p>")
        self.same('<p class="part-meta">', "</p>")
        self.same('<section id="fix-first">', "</tbody>")
        self.same("<h3>Worth a look</h3>", "</tbody>")

    def test_habits(self):
        self.same('<div class="auto-next" id="automate-next">', '<div class="split">')
        for name in ("HABIT_NOTES", "MILESTONES", "LIMIT_RECS"):
            self.assertEqual(json.loads(script_value(self.out, name)), json.loads(script_value(TEMPLATE, name)), name)

    def test_chart_data(self):
        self.assertEqual(script_value(self.out, "END"), script_value(TEMPLATE, "END"))
        self.assertEqual(json.loads(script_value(self.out, "CUBE")), self.history["cube"])
        self.assertEqual(json.loads(script_value(self.out, "SCOPE")), json.loads(script_value(TEMPLATE, "SCOPE")))
        self.assertEqual(json.loads(script_value(self.out, "LIMITS")), self.history["limits"])

    def test_since_last_report_is_the_collectors(self):
        # the page shows the collector's numbers as they are, and the sample report's own numbers are the collector's too
        self.assertEqual(self.history["since_last_report"]["status"], "ok")
        self.assertEqual(json.loads(script_value(self.out, "SINCE")), self.history["since_last_report"])
        self.assertEqual(json.loads(script_value(TEMPLATE, "SINCE")), self.history["since_last_report"])

    def test_nothing_else_changes(self):
        """Outside the filled regions, the page is the template: the style, the script and the fixed copy."""
        self.assertEqual(fill_report_style(self.out), fill_report_style(TEMPLATE))
        tail = TEMPLATE[TEMPLATE.index("const HABIT_TRIALS"):]
        self.assertTrue(self.out.endswith(tail))

    def test_same_input_same_file(self):
        self.assertEqual(build(sample(), self.history), self.out)

    def test_filled_report_passes_the_design_check(self):
        c = sample()
        c["overview"]["summary"] = {"lead": "Most of your restarts begin on new work.",
                                    "body": "Familiar projects start with a brief now. Very long sessions take most of your usage."}
        c["habits"]["notes"] = {"clear": {"lead": "Restarts rose on new work.", "body": "New projects don’t start with a brief yet."}}
        c["habits"]["milestones"] = [{"week": "2026-08-17", "label": "Saved global rules"}]
        c["habits"]["automate"] = [{"ask": "Summarize this week’s commits", "count": "5 times in 4 weeks", "recommendation": {
            "app": "claude-desktop", "line": "Ask Claude Code to summarize your commits every Friday as a scheduled task.",
            "prompt": "Every Friday, summarize this week’s commits. Set that up as a scheduled task.\nShow me the task first, and wait for my yes."}}]
        d = Path(self.tmp)
        (d / "content.json").write_text(json.dumps(c))
        (d / "schedule.json").write_text(json.dumps(SCHEDULE_ON))
        history = d / "history.json"
        args = [sys.executable, str(FILL), str(d / "content.json"), "--candidates", str(ROOT / "tests/fixtures/sample-candidates.json"),
                "--evidence", str(ROOT / "tests/fixtures/sample-collector.json"), "--evidence", str(history),
                "--schedule", str(d / "schedule.json"), "--out", str(d / "report.html"), "--no-finish"]
        subprocess.run(args, check=True, capture_output=True)
        r = subprocess.run([sys.executable, str(SKILL / "scripts/check_report.py"), str(d / "report.html"),
                            "--candidates", str(ROOT / "tests/fixtures/sample-candidates.json"),
                            "--evidence", str(ROOT / "tests/fixtures/sample-collector.json"), "--evidence", str(history)],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Design check passed.", r.stdout)


def fill_report_style(html):
    return re.search(r"<style>.*?</style>", html, re.S)[0]


class States(unittest.TestCase):
    def test_coverage_line(self):
        out = build(sample())
        self.assertIn("This review reads your sessions from Nov 16 to Nov 29, since your last review. Charts and 4-week numbers run "
                      "through Nov 29, the end of the last full week, and skills were checked on Nov 29.", out)

    def test_coverage_line_across_years_and_with_left_out(self):
        c = first_review(sample())
        c["overview"]["left_out"] = "It leaves out your `atlas` project, as you asked."
        cands = copy.deepcopy(CANDIDATES)
        cands["review"]["window"] = ["2025-11-30", "2026-11-29"]
        out = build(c, candidates=cands)
        self.assertIn("This review reads your sessions from Nov 30, 2025 to Nov 29, 2026. Charts and 4-week numbers run through "
                      "Nov 29, 2026, the end of the last full week, and skills were checked on Nov 29, 2026. It leaves out your "
                      "<code>atlas</code> project, as you asked.", out)

    def test_coverage_line_starts_on_the_first_saved_session(self):
        # MEL-200: a first review over a year when the apps kept six months starts where the Habits page does
        cands = copy.deepcopy(CANDIDATES)
        cands["review"]["window"] = ["2025-11-30", "2026-11-29"]
        days = lambda *ds: [{"date": d, "sessions": 1} for d in ds]
        cube = [{"week": "2026-06-22", "source": "cursor", "category": "coding", "sessions": 2, "days": days("2026-06-24", "2026-06-26")},
                {"week": "2026-11-09", "source": "codex", "category": "coding", "sessions": 1, "days": days("2026-11-10")},
                {"week": "2026-11-23", "source": "codex", "category": "coding", "sessions": 1}]
        history = {**HISTORY, "cube": cube, "scope": {"retention_days": 30, "sources": [
            {"id": "codex", "state": "logs"}, {"id": "cursor", "state": "logs"}, {"id": "antigravity", "state": "not_found"}]}}
        out = build(first_review(sample()), history=history, candidates=cands)
        self.assertIn("This review reads your sessions from Jun 24 to Nov 29. Your apps kept nothing older. Charts and 4-week numbers", out)
        scope = json.loads(script_value(out, "SCOPE"))
        self.assertEqual(scope["first_day"], "2026-06-24")
        self.assertEqual([s.get("first_session") for s in scope["sources"]], ["2026-11-10", "2026-06-24", None])
        # a later review whose window starts after the first saved session keeps the window's first day
        later = build(sample(), history=history)
        self.assertIn("This review reads your sessions from Nov 16 to Nov 29, since your last review. Charts", later)
        self.assertNotIn("kept nothing older", region(later, '<p class="def report-span">', "</p>"))

    def test_first_review_has_no_follow_up(self):
        out = build(first_review(sample()))
        self.assertNotIn('id="last-cycle"', out)
        self.assertNotIn("since your last review", region(out, '<p class="def report-span">', "</p>"))

    def test_follow_up_leaves_out_an_empty_group(self):
        c = sample()
        c["overview"]["follow_up"]["revise"] = []
        out = region(build(c), '<section id="last-cycle"', "</section>")
        self.assertIn("<h4>Keep doing these</h4>", out)
        self.assertNotIn("Try more", out)

    def test_no_recommendations(self):
        cands = copy.deepcopy(CANDIDATES)
        c = no_cards(sample(), "none", cands)
        c["recommendations"]["none_note"] = "Your sessions this time were short fixes on familiar work."
        out = build(c, candidates=cands)
        self.assertIn('data-findings-state="none"', out)
        self.assertNotIn("<article", out)
        self.assertNotIn('<p class="headline"><strong>Most of these', out)
        self.assertIn('<p class="def">Your sessions this time were short fixes on familiar work. Your trends and usage are still in the report.</p>', out)
        self.assertNotIn("See repeat work you could save as a skill", out)

    def test_sparse_review(self):
        cands = copy.deepcopy(CANDIDATES)
        c = no_cards(first_review(sample()), "sparse", cands)
        c["overview"].update(state="sparse", includes={"line": "3 sessions from Codex · Nov 16–29",
                                                       "rows": [{"kind": "Coding", "sessions": 2}, {"kind": "Research", "sessions": 1}],
                                                       "note": None})
        del c["overview"]["explore"]
        out = build(c, candidates=cands)
        self.assertIn('id="overview" data-history="sparse"', out)
        self.assertIn('data-findings-state="sparse"', out)
        card = region(out, '<div class="overview-sparse">', "</section>")
        self.assertIn("<p>3 sessions from Codex · Nov 16–29</p>", card)
        self.assertIn('<div class="ri-row"><span>Research</span><span>1 session</span></div>', card)
        self.assertNotIn('class="def"', card)
        self.assertNotIn('aria-labelledby="explore-h"', out)
        self.assertNotIn('<section class="icard review-includes overview-sampled"', out)

    def test_no_collector_numbers_means_no_comparison(self):
        # a run without the block, and a review with no collector at all: the page gets no numbers to compare
        self.assertEqual(json.loads(script_value(build(sample()), "SINCE")), {"status": "unavailable"})
        self.assertEqual(json.loads(script_value(build(claude_ai(sample()), history=None, schedule=None, window=None), "SINCE")),
                         {"status": "unavailable"})
        first = {**HISTORY, "since_last_report": {"status": "first_review"}}
        self.assertEqual(json.loads(script_value(build(first_review(sample()), history=first), "SINCE")), {"status": "first_review"})

    def test_claude_ai_sampled(self):
        out = build(claude_ai(sample()), history=None, schedule=None, window=None)
        self.assertIn('id="overview" data-history="sampled"', out)
        self.assertIn("This review reads a sample of your claude.ai sessions from Nov 16 to Nov 29, since your last review, and skills "
                      "were checked on Nov 29.", out)
        self.assertIn('<p>24 sessions sampled from claude.ai · Mar 31–Dec 3</p>', out)
        self.assertNotIn('<div class="overview-sparse">', out)
        self.assertIn('<a class="feedback" id="report-issue" href="https://github.com/txz8096/second-look/issues/new"', out)
        self.assertNotIn('id="fb"', out)
        self.assertNotIn('class="report-opt report-opt-sample"', out)
        self.assertIn("<pre># Second Look profile\ncadence: not set &lt;none&gt;</pre>", out)
        self.assertIn('<section class="icard" id="review-log" aria-labelledby="review-log-title">', out)
        self.assertNotIn('id="review-schedule"', out)
        self.assertEqual(script_value(out, "CUBE"), "[]")
        self.assertEqual(script_value(out, "LIMITS"), "null")
        self.assertEqual(json.loads(script_value(out, "SCOPE"))["sources"][0]["state"], "sampled")

    def test_no_skills(self):
        c = sample()
        c["skills"] = {"state": "none", "state_note": "Checked ~/.claude/skills and ~/.codex/skills; both are empty.",
                       "headline": None, "scan_line": None, "fix": [], "look": []}
        cands = copy.deepcopy(CANDIDATES)
        cands["skills"].update(fix=[], look=[], fixed_by_card={})
        out = build(c, candidates=cands)
        self.assertIn('data-skills-state="none"', out)
        self.assertIn('<p class="part-meta">Checked ~/.claude/skills and ~/.codex/skills; both are empty.</p>', out)
        self.assertNotIn('<section id="fix-first">', out)
        self.assertNotIn("<h3>Worth a look</h3>", out)

    def test_skill_fixed_by_a_card_links_to_it(self):
        c = sample()
        c["skills"]["fix"][0]["fix"] = {"card": "p-rules", "line": "Recommendation 1 fixes this, with your other rules."}
        out = build(c)
        self.assertIn('<td><a href="#p-rules">Recommendation 1 fixes this, with your other rules.</a></td>', out)

    def test_more_to_act_on_with_two_cards(self):
        c = sample()
        two_cards(c)
        c["recommendations"]["more_to_act_on"] = ["fix_first", "more_sessions"]
        out = region(build(c), '<section class="explore briefs-more"', "</section>")
        self.assertIn('aria-labelledby="briefs-more-h">', out)
        self.assertIn("Five skills give wrong information or don’t work.", out)
        self.assertIn('href="#scope-details"', out)
        self.assertNotIn('href="#review-schedule"', out)

    def updates_row(self, n=26):
        names = [f"installed-{i + 1}" for i in range(n)]
        return {"name": f"{n} installed skill{'' if n == 1 else 's'}", "skills": names, "update": True,
                "issue": "have updates at their source" if n > 1 else "has an update at its source", "why": None,
                "fix": {"app": "claude-desktop", "minutes": 5, "line": "Ask Claude Code to update them from source.",
                        "prompt": "Update these skills from their source: " + ", ".join(names) + ".\nThen tell me what changed."}}

    def more_and_note(self, fix):
        c = sample()
        two_cards(c)
        c["recommendations"]["more_to_act_on"] = ["fix_first"]
        c["skills"]["fix"] = fix
        out = build(c)
        return (region(out, '<section class="explore briefs-more"', "</section>"),
                region(out, '<div class="sec-head"><h3>Skills to fix</h3>', "</div>"))

    def test_skills_with_only_updates_are_not_called_wrong(self):
        more, note = self.more_and_note([self.updates_row()])
        self.assertIn('<span class="dest-d">26 installed skills have updates at their source.</span>', more)
        self.assertIn('<p class="sec-note">These installed skills have a newer version at their source. '
                      'None is confirmed wrong. Update them to stay current.</p>', note)
        for text in (more, note):
            self.assertNotIn("wrong information", text)
            self.assertNotIn("work", text)
        more, _ = self.more_and_note([self.updates_row(1)])
        self.assertIn('<span class="dest-d">One installed skill has an update at its source.</span>', more)

    def test_skills_wrong_and_with_updates_name_both(self):
        wrong = sample()["skills"]["fix"]
        more, note = self.more_and_note(wrong + [self.updates_row()])
        self.assertIn(f'<span class="dest-d">Five skills give wrong information or don’t work, and 26 installed skills have updates.</span>', more)
        self.assertIn('<p class="sec-note">Second Look confirmed each of these gives wrong information, doesn’t work today '
                      'or has an update at its source. Fix the wrong ones first.</p>', note)
        # the check tells the update row from the others by this mark (MEL-199)
        c = sample()
        c["skills"]["fix"] = wrong + [self.updates_row()]
        rows = region(build(c), '<section id="fix-first">', "</tbody>")
        self.assertEqual(rows.count("<tr data-update>"), 1)
        self.assertIn("<tr data-update><td><b>26 installed skills</b>", rows)
        more, _ = self.more_and_note(wrong[:1] + [self.updates_row(1)])
        self.assertIn('<span class="dest-d">One skill gives wrong information or doesn’t work, and one installed skill has an update.</span>', more)

    def test_skills_confirmed_wrong_keep_their_note(self):
        more, note = self.more_and_note(sample()["skills"]["fix"])
        self.assertIn('<span class="dest-d">Five skills give wrong information or don’t work.</span>', more)
        self.assertIn("Second Look confirmed each of these gives wrong information or doesn’t work today", note)

    def test_schedule_on(self):
        out = region(build(sample()), '<section class="icard" id="review-schedule"', '<section class="icard" id="scope-details"')
        self.assertIn('<p id="schedule-summary">Reviews run every two weeks as a scheduled task in Codex. Next review Dec 13.</p>', out)
        self.assertNotIn("<select", out)
        self.assertNotIn("schedule-off", out)

    def test_schedule_off_offers_the_apps_this_review_read(self):
        out = region(build(sample(), schedule=SCHEDULE_OFF), '<section class="icard" id="review-schedule"', '<section class="icard" id="scope-details"')
        self.assertIn('<div class="schedule-off">', out)
        self.assertNotIn('id="sample-schedule-summary"', out)
        # the window run read 5 Claude Code sessions and 1 Codex session, so Claude Code comes first
        self.assertIn('data-app="claude-desktop" data-app-name="Claude Code"', out)
        self.assertIn('<option value="claude-desktop" selected>Claude Code</option>\n              <option value="codex">Codex</option>', out)
        self.assertIn("Open in Claude Code", out)
        self.assertNotIn('<span class="schedule-app">Codex</span>', out)

    def test_schedule_off_ends_recommendations_and_skills_with_the_suggestion(self):
        out = build(sample(), schedule=SCHEDULE_OFF)
        for page, title in (("part-2", "Keep the recommendations coming"), ("part-3", "Catch skills as they fall behind")):
            end = region(out, f'<section class="schedule-end" aria-labelledby="{page}-schedule-h"', '<!-- ')
            self.assertNotIn("hidden>", end.split("\n")[0])
            self.assertIn(f'<h3 id="{page}-schedule-h">{title}</h3>', end)
            self.assertIn('data-app="claude-desktop" data-app-name="Claude Code"', end)
            self.assertIn('<option value="claude-desktop" selected>Claude Code</option>\n            <option value="codex">Codex</option>', end)
            self.assertIn("Open in Claude Code", end)
            self.assertIn('<a href="#review-schedule">Settings</a>', end)

    def test_schedule_on_or_unknown_leaves_the_page_ends_out(self):
        for out in (build(sample()), build(claude_ai(sample()), history=None, schedule=None, window=None)):
            self.assertNotIn("schedule-end", out.split("</style>", 1)[1])

    def test_schedule_off_with_neither_runner(self):
        window = copy.deepcopy(WINDOW)
        window["session_ids"] = {"cursor": "00000009"}
        cands = copy.deepcopy(CANDIDATES)
        cands["review"]["app"] = "Grok Build"
        out = build(sample(), schedule=SCHEDULE_OFF, window=window, candidates=cands)
        self.assertIn("<p>Ask your assistant to set up a recurring Second Look review.</p>", out)
        self.assertNotIn("try-schedule", region(out, '<section class="icard" id="review-schedule"', '<section class="icard" id="scope-details"'))
        self.assertEqual(out.count("<p>Ask your assistant to set up a recurring Second Look review.</p>"), 3)

    def test_reminders(self):
        s = dict(SCHEDULE_ON, method="notify", app=None)
        self.assertIn('<p id="schedule-summary">You get a reminder every two weeks. Next reminder Dec 13.</p>', build(sample(), schedule=s))

    def test_no_automation(self):
        c = sample()
        c["habits"]["automate"] = []
        self.assertNotIn('id="automate-next"', build(c))


class Text(unittest.TestCase):
    def test_marks(self):
        c = sample()
        c["overview"]["summary"]["body"] = ("You {{restarts|started over}} less, see [the first card](#p-rules) and "
                                            "[the docs](https://example.com/a?b=1&c=2). `pr-review` < 3 times.")
        out = region(build(c), '<p class="summary">', "</p>")
        self.assertIn('<span class="term" tabindex="0" aria-describedby="def-restarts-overview">started over<span class="term-card" '
                      'role="tooltip" id="def-restarts-overview">A new session that opens with mostly the same request as one from the '
                      'last two days, in the same app. It usually means the first try went off track.</span></span>', out)
        self.assertIn('<a href="#p-rules">the first card</a>', out)
        self.assertIn('<a href="https://example.com/a?b=1&amp;c=2" target="_blank" rel="noopener">the docs</a>', out)
        self.assertIn("<code>pr-review</code> &lt; 3 times.", out)

    def test_habit_notes_show_no_marks(self):
        """The charts draw these notes as plain text, so a mark left in one would print as characters."""
        c = sample()
        c["habits"]["notes"] = {
            "clear": {"lead": "Both `atlas-web` and `field_notes` grew busy.", "body": "You {{restarts|started over}} less in `atlas-web`."},
            "check": {"lead": "See [the first card](#p-rules).", "body": "{{checking}} rose in your `unrecorded-name` project."}}
        notes = json.loads(script_value(build(c), "HABIT_NOTES"))
        self.assertEqual(notes, {
            "clear": {"lead": "Both atlas-web and field_notes grew busy.", "body": "You started over less in atlas-web."},
            "check": {"lead": "See the first card.", "body": "output checking rose in your unrecorded-name project."}})

    def test_project_names_are_plain_text(self):
        """GLOSSARY.md, Project: a report writes a project's name in plain text. Other names keep code style."""
        c = sample()
        c["overview"]["summary"]["body"] = "Your `atlas-web` project grew, and `pr-review` ran twice."
        c["recommendations"]["headline"]["body"] = "Most come from your `field_notes` project."
        c["recommendations"]["cards"][0]["evidence"]["text"] = "6 sessions in `atlas-web` in the last 4 weeks."
        c["skills"]["look"][0]["issue"] = "`atlas-web` and `pr-review` overlap."
        history = {**HISTORY, "projects": {"s1": "atlas-web", "s2": "chat demo"}}
        out = build(c, history, window={**WINDOW, "projects": {"s3": "field_notes"}})
        self.assertIn("Your atlas-web project grew, and <code>pr-review</code> ran twice.", out)
        self.assertIn("Most come from your field_notes project.", out)
        self.assertIn("6 sessions in atlas-web in the last 4 weeks.", out)
        # the Skills page names skills, and a skill can share a project's name
        self.assertIn("<code>atlas-web</code> and <code>pr-review</code> overlap.", out)
        # a name the word check would flag stays in code style, which the check leaves alone
        c["overview"]["summary"]["body"] = "Your `chat demo` project grew."
        self.assertIn("<code>chat demo</code>", build(c, history))

    def test_every_habit_has_its_definition(self):
        defs = fill_report.habit_definitions(TEMPLATE, (SKILL / "references/design-system.md").read_text())
        self.assertEqual(set(defs), set(fill_report.report_content.HABITS))
        self.assertTrue(defs["helper"].startswith("A helper agent works on the side"))
        self.assertTrue(defs["rules-retyped"].startswith("A rule typed by hand"))

    def test_one_card_per_habit_per_section(self):
        c = sample()
        c["overview"]["summary"]["body"] = "{{corrections}} rose, and {{corrections|fixes}} cluster on new work."
        out = region(build(c), '<p class="summary">', "</p>")
        self.assertEqual(out.count('class="term-card"'), 1)
        self.assertIn("and fixes cluster", out)

    def test_prompt_kept_as_written(self):
        c = sample()
        c["recommendations"]["cards"][0]["recommendation"]["prompt"] = "Keep <b>this</b> & {{that}} `as is`."
        self.assertIn("<pre>Keep &lt;b&gt;this&lt;/b&gt; &amp; {{that}} `as is`.</pre>", build(c))

    def test_two_quotes(self):
        c = sample()
        ev = next(k for k in c["recommendations"]["cards"] if k["id"] == "p-brief")["evidence"]
        ev["quote"], ev["quote_note"] = ["still not working", "还是不行"], None
        out = region(build(c), '<article id="p-brief"', "</article>")
        self.assertIn("<blockquote>“still not working”</blockquote>\n    <blockquote>“还是不行”</blockquote></div>", out)

    def test_inline_minutes(self):
        out = build(sample())
        self.assertIn("to replace the old pricing table (5&nbsp;min).</p>", out)


class CommandLine(unittest.TestCase):
    def run_fill(self, content, *extra):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        (d / "c.json").write_text(json.dumps(content))
        (d / "h.json").write_text(json.dumps(HISTORY))
        (d / "s.json").write_text(json.dumps(SCHEDULE_ON))
        r = subprocess.run([sys.executable, str(FILL), str(d / "c.json"), "--candidates", str(ROOT / "tests/fixtures/sample-candidates.json"),
                            "--evidence", str(d / "h.json"), "--schedule", str(d / "s.json"), "--out", str(d / "r.html"), "--no-finish", *extra],
                           capture_output=True, text=True)
        return r, d / "r.html"

    def test_bad_content_writes_nothing(self):
        c = sample()
        c["recommendations"]["cards"][0]["title"] = "Has <b>HTML</b>"
        r, out = self.run_fill(c)
        self.assertEqual(r.returncode, 1)
        self.assertIn("Content check failed:", r.stdout)
        self.assertIn("recommendations.cards[0].title: has HTML", r.stdout)
        self.assertFalse(out.exists())

    def test_two_runs_give_the_same_bytes(self):
        r1, out1 = self.run_fill(sample())
        r2, out2 = self.run_fill(sample())
        self.assertEqual((r1.returncode, r2.returncode), (0, 0), r1.stderr + r2.stderr)
        self.assertEqual(out1.read_bytes(), out2.read_bytes())

    def test_local_review_needs_the_history_run(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        (d / "c.json").write_text(json.dumps(sample()))
        r = subprocess.run([sys.executable, str(FILL), str(d / "c.json"), "--candidates", str(ROOT / "tests/fixtures/sample-candidates.json"),
                            "--evidence", str(ROOT / "tests/fixtures/sample-collector.json"), "--out", str(d / "r.html"), "--no-finish"],
                           capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("all-history run", r.stderr)

    def test_drafts_from_another_folder_are_saved_beside_the_report(self):
        """Antigravity drafts in its own scratch folder; the next review reads both files next to the report."""
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        scratch, reports = d / "scratch", d / ".second-look/reports"
        scratch.mkdir()
        (d / "h.json").write_text(json.dumps(HISTORY))
        (d / "s.json").write_text(json.dumps(SCHEDULE_ON))
        (scratch / "k.json").write_text(json.dumps(CANDIDATES))

        def fill(content, candidates):
            return subprocess.run([sys.executable, str(FILL), str(content), "--candidates", str(candidates), "--evidence", str(d / "h.json"),
                                   "--schedule", str(d / "s.json"), "--out", str(reports / "2026-11-29.html"), "--no-finish"],
                                  capture_output=True, text=True)

        bad = sample()
        bad["recommendations"]["cards"][0]["title"] = "Has <b>HTML</b>"
        (scratch / "c.json").write_text(json.dumps(bad))
        self.assertEqual(fill(scratch / "c.json", scratch / "k.json").returncode, 1)
        self.assertFalse(reports.exists())  # a draft that fails its check is never saved

        (scratch / "c.json").write_text(json.dumps(sample()))
        r = fill(scratch / "c.json", scratch / "k.json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        saved = reports / "2026-11-29.content.json", reports / "2026-11-29.candidates.json"
        self.assertEqual([json.loads(f.read_text()) for f in saved], [sample(), CANDIDATES])
        # other apps write them there to begin with, and the build leaves them as they are
        before = [f.read_bytes() for f in saved]
        r = fill(*saved)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("Saved", r.stdout)
        self.assertEqual([f.read_bytes() for f in saved], before)

    def test_blocked_browser_says_the_report_is_complete(self):
        """A sandbox that stops Chrome must not send the app back for a run outside it."""
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        blocked = d / "chrome"
        blocked.write_text("#!/bin/sh\nexit 1\n")
        blocked.chmod(0o755)
        (d / "r.html").write_text(TEMPLATE)
        r = subprocess.run([sys.executable, str(SKILL / "scripts/prerender.py"), str(d / "r.html")], capture_output=True, text=True,
                           env=dict(os.environ, SECOND_LOOK_CHROME=str(blocked)))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("The report is complete", r.stdout)
        self.assertIn("Don't run this again outside the sandbox", r.stdout)
        self.assertEqual((d / "r.html").read_text(), TEMPLATE)


NO_SESSIONS = {"preflight": {"status": "no_session_evidence", "from": "2026-11-16", "to": "2026-11-29", "all_history": False},
               "session_ids": {}, "tools": {}}


class DataCheck(unittest.TestCase):
    """No session in the review window: no report, and --data-check builds the data check from the collector runs alone."""

    def build(self):
        return fill_report.build(fill_report.data_check_content(NO_SESSIONS), {}, TEMPLATE, HISTORY, NO_SESSIONS, SCHEDULE_OFF)

    def test_page(self):
        out = self.build()
        self.assertIn('id="overview" data-history="no-sessions"', out)
        self.assertIn("<h1>No new sessions for Nov 16–Nov 29</h1>", out)
        self.assertIn('<a href="#overview" data-page="overview">Data check</a>', out)
        self.assertIn('<span class="report-pick-t">Data check</span>', out)
        self.assertEqual(json.loads(script_value(out, "CHECK_WINDOW")), ["2026-11-16", "2026-11-29"])
        self.assertIn('class="icard checked-sources"', out)
        self.assertIn("View sample report", out)
        self.assertIn('class="add-sessions"', out)
        # nothing from the sample report's findings or coverage line
        for gone in ('class="icard review-includes"', 'id="last-cycle"', 'class="report-span"', "<article ", "New work is where things go wrong"):
            self.assertNotIn(gone, out)

    def test_a_window_with_sessions_gets_no_data_check(self):
        with self.assertRaises(fill_report.FillError):
            fill_report.data_check_content(WINDOW)

    def test_other_states_drop_the_checked_card(self):
        self.assertNotIn('class="icard checked-sources"', build(sample()))
        self.assertEqual(script_value(build(sample()), "CHECK_WINDOW"), "null")

    def run_fill(self, *args):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        (d / "w.json").write_text(json.dumps(NO_SESSIONS))
        (d / "h.json").write_text(json.dumps(HISTORY))
        (d / "s.json").write_text(json.dumps(SCHEDULE_OFF))
        r = subprocess.run([sys.executable, str(FILL), *args, "--evidence", str(d / "w.json"), "--evidence", str(d / "h.json"),
                            "--schedule", str(d / "s.json"), "--out", str(d / "r.html"), "--no-finish"], capture_output=True, text=True)
        return r, d / "r.html"

    def test_no_report_without_sessions(self):
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        (d / "c.json").write_text(json.dumps(sample()))
        r, out = self.run_fill(str(d / "c.json"), "--candidates", str(ROOT / "tests/fixtures/sample-candidates.json"))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("no_session_evidence", r.stderr)
        self.assertIn("--data-check", r.stderr)
        self.assertFalse(out.exists())

    def test_data_check_command(self):
        r, out = self.run_fill("--data-check")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('data-history="no-sessions"', out.read_text())


class Cut(unittest.TestCase):
    """The collector's cut moves back to the first week history.json kept from before it, so the
    charts and the cut agree, as check_report.py requires."""

    SCOPE = {"retention_days": 30, "sources": [{"id": "claude_code", "state": "logs", "cut": "2026-11-05"},
                                               {"id": "codex", "state": "logs"}]}

    def test_cut_moves_to_the_first_saved_week(self):
        cube = [{"week": "2026-10-19", "source": "claude_code", "sessions": 3},
                {"week": "2026-10-12", "source": "claude_code", "sessions": 0},
                {"week": "2026-10-05", "source": "codex", "sessions": 4}]
        out = fill_report.earliest_cut(self.SCOPE, cube)
        self.assertEqual(out["sources"][0]["cut"], "2026-10-19")
        self.assertEqual(self.SCOPE["sources"][0]["cut"], "2026-11-05", "the collector's copy stays as it was")
        self.assertNotIn("cut", out["sources"][1])

    def test_cut_stays_when_nothing_is_older(self):
        cube = [{"week": "2026-11-02", "source": "claude_code", "sessions": 3}]
        self.assertEqual(fill_report.earliest_cut(self.SCOPE, cube), self.SCOPE)

    def test_filled_report_passes_the_cut_check(self):
        import check_report
        history = {**HISTORY, "scope": self.SCOPE,
                   "cube": [{"week": "2026-10-19", "source": "claude_code", "category": "coding", "project": "p",
                             "project_label": "p", "sessions": 3, "days": {}}]}
        html = build(sample(), history=history)
        scope = json.loads(re.search(r"const SCOPE = (\{.*?\]\});", html).group(1))
        self.assertEqual(check_report.cut_problems(history["cube"], scope), [])


class StateFolder(unittest.TestCase):
    """The schedule comes from the Second Look folder the report is saved in, so a review of another
    home folder (the eval's, or --state-dir) never describes the real one's schedule."""

    def test_folder_above_reports(self):
        self.assertEqual(fill_report.state_dir("/x/.second-look/reports/2026-12-06.html"), "/x/.second-look")

    def test_given_folder_wins(self):
        self.assertEqual(fill_report.state_dir("/x/.second-look/reports/2026-12-06.html", "/y"), "/y")

    def test_otherwise_home(self):
        self.assertEqual(fill_report.state_dir("/tmp/report.html"), str(Path.home() / ".second-look"))

    def test_schedule_read_from_that_folder(self):
        import schedule
        d = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        before = schedule.DIR, schedule.STATE
        self.addCleanup(lambda: setattr(schedule, "DIR", before[0]) or setattr(schedule, "STATE", before[1]))
        (d / "schedule.json").write_text(json.dumps({"enabled": True, "every_days": 7, "method": "notify",
                                                     "last_review": "2026-11-29", "start": "2026-11-01"}))
        status = fill_report.load_schedule(None, str(d))
        self.assertEqual((status["enabled"], status["every_days"], status["last_review"]), (True, 7, "2026-11-29"))


if __name__ == "__main__":
    unittest.main()
