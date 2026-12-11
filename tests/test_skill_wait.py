"""SKILL.md keeps a review waiting while the collector reads a large history.

A first review in Codex once gave up after six minutes because nothing in SKILL.md said how long
the collector takes, or that a sandbox hides the process list. These checks read the text only.
"""
from pathlib import Path
import re
import unittest

SKILL = Path(__file__).resolve().parent.parent / "plugins/second-look/skills/second-look/SKILL.md"
HEADING = "### Waiting for the collector"


def flat(text):
    return re.sub(r"\s+", " ", text)


class CollectorWaitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = SKILL.read_text()
        cls.flat = flat(cls.text)
        start = cls.text.find(HEADING)
        end = cls.text.find("\n## ", start + 1) if start >= 0 else -1
        nxt = cls.text.find("\n### ", start + 1) if start >= 0 else -1
        if nxt >= 0 and (end < 0 or nxt < end):
            end = nxt
        cls.section = flat(cls.text[start:end]) if start >= 0 else ""

    def test_slow_script_is_no_reason_to_stop(self):
        self.assertNotIn("too slow", self.flat)
        bullet = self.flat[self.flat.index("**Change or stand in for a script.**"):]
        bullet = bullet[:bullet.index("- **Leave out sessions")]
        self.assertIn("Waiting for the collector", bullet)
        self.assertIn("hasn't failed", bullet)

    def test_section_exists_once(self):
        self.assertEqual(self.text.count(HEADING), 1)

    def test_gives_a_measured_duration_by_log_size(self):
        self.assertRegex(self.section, r"\d+ minutes? (for each|per) GB")
        self.assertIn("du -sh", self.section)
        self.assertIn("measured", self.section)

    def test_names_the_signals_that_mean_nothing(self):
        # The collector writes --out once, at the end, and a sandbox blocks the process list.
        self.assertIn("`--out`", self.section)
        self.assertRegex(self.section, r"empty or missing")
        self.assertIn("`ps`", self.section)
        self.assertIn("`pgrep`", self.section)

    def test_finish_signal_is_the_command_returning(self):
        self.assertRegex(self.section, r"command returns")
        self.assertRegex(self.section, r"[Nn]ever start a second")

    def test_hung_needs_a_stated_wait(self):
        self.assertRegex(self.section, r"30 minutes")
        self.assertRegex(self.section, r"four times")
        self.assertRegex(self.section, r"run it once more")

    def test_steps_point_at_the_section(self):
        progress = self.flat[self.flat.index("### Progress while it runs"):]
        progress = progress[:progress.index("The lines a local run shows")]
        self.assertIn("Waiting for the collector", progress)
        for command in ("collect.py --first-review --out", "collect.py --all-history --trend --state-dir ~/.second-look --out"):
            after = self.flat[self.flat.index("un `python3 scripts/" + command):][:1400]
            self.assertIn("Waiting for the collector", after, command)

    def test_reports_folder_is_made_before_the_first_pass(self):
        # collect.py opens --out only after reading everything, and never creates its folder.
        make = self.flat.index("`mkdir -p ~/.second-look/reports`")
        self.assertLess(make, self.flat.index("un `python3 scripts/collect.py --first-review --out"))


if __name__ == "__main__":
    unittest.main()
