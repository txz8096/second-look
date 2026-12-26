"""The briefing card (MEL-208): when it appears, and that it asks only for the piece they leave out. Every session is synthetic."""
import datetime as dt
import html
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = ROOT / "plugins/second-look/skills/second-look"
sys.path.insert(0, str(SKILL_DIR / "scripts"))
import check_report  # noqa: E402
import collect  # noqa: E402
import select_cards  # noqa: E402

SKILL = (SKILL_DIR / "SKILL.md").read_text()
PAGE = (SKILL_DIR / "report-template.html").read_text()
CONTENT = json.loads((ROOT / "tests/fixtures/sample-report.content.json").read_text())
CARD = next(c for c in CONTENT["recommendations"]["cards"] if c["id"] == "p-brief")
START = dt.datetime(2026, 11, 16, 15, tzinfo=dt.timezone.utc)
WINDOW = {"preflight": {"from": "2026-11-16", "to": "2026-11-29"}}
BRIEF = ("I want a pricing table for freelancers, because our users can't find what a plan costs. "
         "It must match the current cards and fit on a phone screen: include three plans and no more than one button each.")
SCREENS = ["settings", "onboarding", "billing", "search", "profile", "calendar", "export", "inbox", "reports", "login", "team", "archive"]


def sessions(*specs):
    """Sessions from (day, messages) pairs, read the way the collector reads any app's messages."""
    agg = collect.Agg("codex")
    for i, (day, messages) in enumerate(specs):
        for n, text in enumerate(messages):
            agg.add_prompt(START + dt.timedelta(days=day, minutes=n), f"s{i}", text)
    return collect.sessions_of([agg])


def short(name):
    return f"build the {name} screen"


def total(rows, key):
    return sum(r[key] for r in collect.session_cube(rows))


def briefing_row(rows):
    return {r["line"]: r for r in select_cards.select(WINDOW, {"cube": collect.session_cube(rows)})}["briefing"]


class ReworkCountTests(unittest.TestCase):
    def test_a_corrected_start_without_a_brief_counts_once(self):
        rows = sessions((0, [short("settings"), "No, that's the wrong screen", "still wrong"]))
        self.assertEqual(total(rows, "unbriefed_rework"), 1)

    def test_a_start_with_a_brief_never_counts(self):
        rows = sessions((0, [BRIEF, "No, that's the wrong screen"]))
        self.assertEqual((total(rows, "briefed"), total(rows, "corrections"), total(rows, "unbriefed_rework")), (1, 1, 0))

    def test_a_restart_counts_for_the_session_it_replaced(self):
        opener = "build the settings screen for the atlas phone app with reminders"
        rows = sessions((0, [opener, "thanks"]), (1, [opener + " again", "thanks"]))
        self.assertEqual([(r["restart"], r["redone"]) for r in rows], [(False, True), (True, False)])
        self.assertEqual(total(rows, "unbriefed_rework"), 1)

    def test_corrected_and_started_over_is_one_session(self):
        opener = "build the settings screen for the atlas phone app with reminders"
        rows = sessions((0, [opener, "No, that's the wrong screen"]), (1, [opener + " again", "thanks"]))
        self.assertEqual(total(rows, "unbriefed_rework"), 1)

    def test_the_review_gets_the_sessions_to_open(self):
        rows = sessions((0, [short("settings"), "No, wrong screen"]), (1, [short("billing"), "thanks"]))
        block = collect.briefing_summary(rows)
        self.assertEqual(block["unbriefed_rework"], 1)
        self.assertEqual([(s["id"], s["corrected"], s["started_over"]) for s in block["rework_samples"]],
                         [(collect.evidence_id(rows[0]), True, False)])


class WhenTheCardAppearsTests(unittest.TestCase):
    def test_someone_who_rarely_briefs_and_rarely_redoes_work_gets_no_card(self):
        row = briefing_row(sessions(*[(i, [short(s), "thanks"]) for i, s in enumerate(SCREENS)]))
        self.assertEqual((row["decision"], row["already_done"]), ("dropped", [0, 12]))
        self.assertIn("0 of the 12 without one", row["reason"])

    def test_three_reworked_sessions_make_a_card_and_two_do_not(self):
        for reworked, want in ((2, "dropped"), (3, "kept")):
            with self.subTest(reworked=reworked):
                rows = sessions(*[(i, [short(s), "No, that's wrong" if i < reworked else "thanks"]) for i, s in enumerate(SCREENS)])
                row = briefing_row(rows)
                self.assertEqual(row["decision"], want)
                self.assertIn(f"{reworked} of the 12 without one", row["reason"])

    def test_rework_never_makes_a_card_for_someone_who_mostly_briefs(self):
        rows = sessions(*[(i, [BRIEF if i < 8 else short(s), "No, that's wrong"]) for i, s in enumerate(SCREENS)])
        row = briefing_row(rows)
        self.assertEqual(row["decision"], "dropped")
        self.assertIn("the line is under half", row["reason"])

    def test_rework_outside_the_review_window_does_not_count(self):
        rows = sessions(*[(i, [short(s), "thanks"]) for i, s in enumerate(SCREENS)],
                        *[(day, [f"draft the {day} newsletter", "No, that's wrong"]) for day in (-9, -8, -7)])
        self.assertEqual(briefing_row(rows)["decision"], "dropped")

    def test_history_saved_before_this_count_makes_no_card_on_its_own(self):
        day = {"date": "2026-11-20", "briefable": 20, "briefed": 2}
        rows = select_cards.select(WINDOW, {"cube": [{"source": "codex", "days": [day]}]})
        row = next(r for r in rows if r["line"] == "briefing")
        self.assertEqual(row["decision"], "dropped")
        self.assertIn("18 saved before this was counted aren't included", row["reason"])

    def test_the_card_names_only_the_apps_where_work_was_redone(self):
        day = lambda redone: [{"date": "2026-11-20", "briefable": 8, "briefed": 0, "unbriefed_rework": redone}]
        rows = select_cards.select(WINDOW, {"cube": [{"source": "codex", "days": day(3)}, {"source": "claude_code", "days": day(0)}]})
        self.assertEqual(next(r for r in rows if r["line"] == "briefing")["apps"], ["codex"])


class WordingTests(unittest.TestCase):
    def section(self):
        found = re.search(r"\n- \*\*The briefing card\.\*\*(.*?)\n- \*\*", SKILL, re.S)
        self.assertTrue(found, "SKILL.md has no rules for the briefing card")
        return " ".join(found[1].split())

    def test_the_rules_ask_for_the_one_missing_piece_and_never_the_steps(self):
        text = self.section()
        for words in ("`briefing.rework_samples`", "at least two of the sessions you opened", "that one piece",
                      "never asks for a list of steps", "`sessions_dont_show_it`"):
            self.assertIn(words, text)

    def test_the_sample_prompt_is_the_rule_the_skill_gives(self):
        rule = re.search(r'"where to look"\): "(.*?)" It never', self.section())[1]
        self.assertIn(rule.replace("[piece]", "who it's for"), CARD["recommendation"]["prompt"].replace("’", "'"))

    def test_a_card_from_the_last_review_drops_the_full_brief(self):
        self.assertIn("A card brought back from the last review that asks for a full brief gets this prompt too", self.section())

    def test_claude_ai_uses_the_same_lines(self):
        self.assertIn("under half of at least 10 that started new work had a brief, and at least 3 without one", self.section())

    def test_the_table_gives_the_rework_line(self):
        row = re.search(r"\| `briefing` \|(.*)", SKILL)[1]
        self.assertIn("at least 3 of the sessions without one", row)
        self.assertEqual(select_cards.REWORK_SESSIONS_MIN, 3)

    def test_the_sample_prompt_asks_one_question(self):
        rec = CARD["recommendation"]
        prompt = rec["prompt"].replace("’", "'")
        self.assertIn("who it's for", prompt)
        self.assertIn("ask me that one question", prompt)
        self.assertIn("Don't ask me to write out the steps", prompt)
        for old in ("what done looks like", "3 questions", "Confirm the brief", "limits"):
            self.assertNotIn(old, prompt)
        self.assertEqual(check_report.prompt_problems(rec["prompt"], "Codex"), [])

    def test_every_copy_of_the_card_agrees(self):
        article = html.unescape(re.search(r'<article id="p-brief".*?</article>', PAGE, re.S)[0])
        landing = (ROOT / "src/components/Opportunities.tsx").read_text()
        rec = CARD["recommendation"]
        for words in (CARD["title"], rec["action"]):
            self.assertIn(words, article)
            self.assertIn(words, landing)
        for words in (CARD["summary"], CARD["evidence"]["quote_note"], rec["prompt"]):
            self.assertIn(words, article)


if __name__ == "__main__":
    unittest.main()
