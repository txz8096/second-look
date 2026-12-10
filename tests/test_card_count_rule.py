"""The number of cards comes from the evidence alone: SKILL.md never asks a review to fill the page to a number."""
import re
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent / "plugins/second-look/skills/second-look/SKILL.md"


class CardCountRuleTests(unittest.TestCase):
    def setUp(self):
        self.text = re.sub(r"\s+", " ", SKILL.read_text())

    def test_no_rule_pads_the_report_to_a_number(self):
        for padding in ("Aim for three", "to reach three", "until the report has three", "may reach with Hunch"):
            self.assertNotIn(padding, self.text)

    def test_a_short_report_is_allowed(self):
        self.assertIn("Never keep a card to reach a number", self.text)


if __name__ == "__main__":
    unittest.main()
