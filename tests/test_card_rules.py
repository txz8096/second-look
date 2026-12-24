"""The card rules a script can decide from the collector's numbers (scripts/card_rules.py), with no model and no report.

One case per mistake a real report has made, so a repeat fails here before a review runs. Synthetic numbers only."""
import re
import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "plugins/second-look/skills/second-look/scripts"
sys.path.insert(0, str(SCRIPTS))

import card_rules as rules  # noqa: E402
import check_report as check  # noqa: E402

LINES = ("LONG_SHARE_MIN", "LIMIT_HITS_MIN", "FLAGGED_MIN", "FLAGGED_SESSIONS_MIN", "BRIEFED_MAX", "HABIT_SESSIONS_MIN",
         "READ_HEAVY_MIN", "LIGHT_SHARE_MIN", "RATE_BLOCKS", "APP_NAMES")
DECISIONS = ("strong_signals", "mostly_done", "habit_count", "app_shows_habit", "helper_covered_by_long",
             "helper_saving_field", "whole_percent", "block_of", "number")


class OnePlaceTests(unittest.TestCase):
    """Each line exists once: check_report.py uses card_rules.py's, and keeps no copy of its own."""

    def test_the_report_check_uses_the_shared_lines(self):
        for name in LINES + DECISIONS:
            self.assertIs(getattr(check, name), getattr(rules, name), name)

    def test_the_report_check_defines_none_of_them_itself(self):
        source = (SCRIPTS / "check_report.py").read_text(encoding="utf-8")
        for name in LINES:
            self.assertIsNone(re.search(rf"^{name}\s*=", source, re.M), f"check_report.py sets {name} itself")
        for name in DECISIONS:
            self.assertIsNone(re.search(rf"^def {name}\(", source, re.M), f"check_report.py defines {name} itself")

    def test_the_rules_need_no_report_code(self):
        source = (SCRIPTS / "card_rules.py").read_text(encoding="utf-8")
        self.assertNotIn("import check_report", source)
        self.assertNotIn("html", source.lower())


class AppWithoutTheHabitTests(unittest.TestCase):
    """PR #194 (MEL-214): a briefing card named Codex, whose new-work sessions all started with a brief."""

    def test_an_app_where_every_session_already_does_it_doesnt_show_the_habit(self):
        self.assertFalse(rules.app_shows_habit({"briefable": 12, "briefed": 12}, "briefed", "briefable"))

    def test_an_app_with_sessions_that_didnt_shows_it(self):
        self.assertTrue(rules.app_shows_habit({"briefable": 12, "briefed": 5}, "briefed", "briefable"))

    def test_an_app_nothing_counts_is_left_alone(self):
        self.assertTrue(rules.app_shows_habit({"sessions": 40}, "briefed", "briefable"))
        # the agent's checks are counted only in apps that log its tool calls
        self.assertTrue(rules.app_shows_habit({"edited": 9, "agent_checked": 9, "logged": 0}, "agent_checked", "edited"))

    def test_an_unchecked_ship_shows_the_habit_even_when_every_edit_was_checked(self):
        counted = {"edited": 9, "agent_checked": 9, "logged": 9}
        self.assertFalse(rules.app_shows_habit(counted, "agent_checked", "edited"))
        self.assertTrue(rules.app_shows_habit({**counted, "unchecked_ships": 1}, "agent_checked", "edited"))

    def test_which_counts_a_candidate_is_held_to(self):
        self.assertEqual(rules.habit_count({"area": "briefing"}, {})[:2], ("briefed", "briefable"))
        checks = {"agent_checked": 82, "sessions_with_edits": 93}
        agent = {"area": "verification", "already_done": [82, 93], "evidence": ["agent_checks"]}
        self.assertEqual(rules.habit_count(agent, checks)[:2], ("agent_checked", "edited"))
        own = {"area": "verification", "already_done": [4, 30], "evidence": ["last_4_weeks.checked"]}
        self.assertEqual(rules.habit_count(own, checks)[:2], ("checked", "build"))
        self.assertIsNone(rules.habit_count({"area": "corrections", "already_done": None}, checks))


class HelperBesideLongSessionsTests(unittest.TestCase):
    """PR #197 (MEL-215): a helper-agent card stood beside the long-session card that already covered its saving."""

    def test_dropped_when_what_it_adds_rounds_to_zero(self):
        self.assertTrue(rules.helper_covered_by_long(0.004, {"p-long"}))
        self.assertTrue(rules.helper_covered_by_long(0.0, {"p-long"}))

    def test_stands_from_half_a_percent(self):
        self.assertEqual(rules.whole_percent(0.005), 1)
        self.assertFalse(rules.helper_covered_by_long(0.005, {"p-long"}))

    def test_stands_with_no_long_session_card_or_no_number(self):
        self.assertFalse(rules.helper_covered_by_long(0.0, set()))
        self.assertFalse(rules.helper_covered_by_long(None, {"p-long"}))

    def test_its_saving_leaves_out_what_the_long_session_card_counts(self):
        self.assertEqual(rules.helper_saving_field(True), "lookup_carry_share_without_long")
        self.assertEqual(rules.helper_saving_field(False), "lookup_carry_share")


class MostSessionsAlreadyDoItTests(unittest.TestCase):
    """The Dec 3 Codex report: its one card stayed with 84 of 97 sessions already doing the thing."""

    def test_more_than_half_argues_against_the_card(self):
        self.assertTrue(rules.mostly_done([84, 97]))
        self.assertTrue(rules.mostly_done([6, 11]))

    def test_half_or_fewer_leaves_it(self):
        self.assertFalse(rules.mostly_done([5, 10]))
        self.assertFalse(rules.mostly_done([0, 3]))

    def test_evidence_with_its_own_rate_cant_leave_the_rate_out(self):
        # that report recorded already_done as null; a candidate resting on one of these blocks has to give the rate
        self.assertEqual(rules.block_of(["agent_checks"], rules.RATE_BLOCKS), "agent_checks")
        self.assertEqual(rules.block_of(["last_4_weeks.briefed.now"], rules.RATE_BLOCKS), "last_4_weeks.briefed")
        self.assertIsNone(rules.block_of(["usage.long_share", "codex:0a1b2c3d"], rules.RATE_BLOCKS))


class UnderTheLineTests(unittest.TestCase):
    """PR #168 (MEL-167): a candidate under its line was kept to fill the page. The numbers alone ask for no candidate there."""

    def signals(self, **blocks):
        return [what for what, _, _ in rules.strong_signals(blocks)]

    def test_two_corrections_in_one_session_are_no_signal(self):
        under = {"by_project": [{"project": "deck", "flagged": 2, "flagged_sessions": 1}]}
        self.assertEqual(self.signals(corrections=under), [])
        across_one = {"by_project": [{"project": "deck", "flagged": 3, "flagged_sessions": 1}]}
        self.assertEqual(self.signals(corrections=across_one), [])

    def test_three_across_two_sessions_are(self):
        at = {"by_project": [{"project": "deck", "flagged": 3, "flagged_sessions": 2}]}
        self.assertEqual(len(self.signals(corrections=at)), 1)

    def test_each_line_sits_where_it_was_set(self):
        self.assertEqual(self.signals(usage={"long_share": 0.09}), [])
        self.assertEqual(len(self.signals(usage={"long_share": 0.1})), 1)
        self.assertEqual(self.signals(delegation={"read_heavy_usage_share": 0.09}), [])
        self.assertEqual(len(self.signals(delegation={"read_heavy_usage_share": 0.1})), 1)
        self.assertEqual(self.signals(usage={"strongest_light": {"level": "strongest", "light_share": 0.04}}), [])
        self.assertEqual(len(self.signals(usage={"strongest_light": {"level": "strongest", "light_share": 0.05}})), 1)
        few = {"briefed": {"now": 0.2, "sessions_now": 9}}
        self.assertEqual(self.signals(last_4_weeks=few), [])
        enough = {"briefed": {"now": 0.49, "sessions_now": 10}}
        self.assertEqual(len(self.signals(last_4_weeks=enough)), 1)
        none = {"apps": [{"id": "codex", "since_review": 0, "weekly": {"since_review": 0}}]}
        self.assertEqual(self.signals(limits=none), [])
        one = {"apps": [{"id": "codex", "since_review": 0, "weekly": {"since_review": 1}}]}
        self.assertEqual(len(self.signals(limits=one)), 1)


if __name__ == "__main__":
    unittest.main()
