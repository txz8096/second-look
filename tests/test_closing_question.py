"""A review never asks the user to choose recommendations: the report's buttons start one, and the next review
reads what they tried from their sessions."""
import re
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent / "plugins/second-look/skills/second-look/SKILL.md"
RULE = "Never ask which recommendations they want to try"


class ClosingQuestion(unittest.TestCase):
    def setUp(self):
        self.text = re.sub(r"\s+(?:> )?", " ", SKILL.read_text(encoding="utf-8"))

    def test_the_rule_is_stated(self):
        self.assertTrue(RULE in self.text, "SKILL.md no longer says: " + RULE)

    def test_no_other_line_asks_for_a_choice(self):
        rest = self.text.replace(RULE, "")
        self.assertEqual(re.findall(r"which recommendations? (?:they|you) want to try", rest), [])


if __name__ == "__main__":
    unittest.main()
