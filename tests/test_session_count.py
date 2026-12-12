"""Synthetic data only: the collector states the session count once, and SKILL.md names where to read it.

A review once told the user "422 Claude Code sessions" for a window with 47: `session_ids` lists the IDs as
one string, and 422 was that string's length. The count now has its own block, `sessions_read`.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import fake_histories as fake
from test_report_data import SCRIPTS

SKILL = (SCRIPTS.parent / "SKILL.md").read_text()
# real, again, scheduled, old and headless; each app's helper runs are not sessions
PER_APP = 5


class SessionCountTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as home:
            fake.claude_code(home)
            fake.codex(home)
            out = Path(home) / "run.json"
            subprocess.run([sys.executable, str(SCRIPTS / "collect.py"), "--home", home, "--all-history", "--out", str(out)],
                           capture_output=True, text=True, check=True)
            cls.got = json.loads(out.read_text())

    def test_the_collector_states_the_count_with_helper_and_headless_runs_in_the_history(self):
        self.assertEqual(self.got["sessions_read"], {"total": 2 * PER_APP, "by_app": {"claude_code": PER_APP, "codex": PER_APP}})

    def test_the_count_matches_the_ids_listed_and_every_other_block(self):
        by_app = self.got["sessions_read"]["by_app"]
        for app, listed in self.got["session_ids"].items():
            with self.subTest(app=app):
                self.assertEqual(len(listed.split()), by_app[app])
                self.assertEqual(self.got["tools"][app]["sessions"], by_app[app])
                self.assertEqual(self.got["project_coverage"][app]["sessions"], by_app[app])
                # the wrong number a review once reported: the length of the string of IDs
                self.assertNotEqual(len(listed), by_app[app])
        self.assertEqual(set(by_app), set(self.got["session_ids"]))
        self.assertEqual(self.got["sessions_read"]["total"], sum(by_app.values()))

    def test_skill_names_the_block_for_the_progress_line_and_the_reports_count(self):
        progress = SKILL.split("### Progress while it runs")[1].split("\n### ")[0]
        self.assertIn("`sessions_read` block (`total`, and `by_app` for each app)", progress)
        one_count = SKILL.split("**One session count.**")[1].split("\n\n")[0]
        self.assertIn("`sessions_read` block", one_count)
        self.assertIn("never take its length as a count", " ".join(SKILL.split()))


if __name__ == "__main__":
    unittest.main()
