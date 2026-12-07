"""The synthetic history in eval_fixture.py plants what the collector has to surface for a review to find it."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
COLLECT = HERE.parent / "plugins/second-look/skills/second-look/scripts/collect.py"


class SameBugFixtureTests(unittest.TestCase):
    """SKILL.md keeps a "same bug fixed again" group at 3+ corrections across at least 2 sessions."""

    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([sys.executable, str(HERE / "eval_fixture.py"), f"{tmp}/home", "--truth", f"{tmp}/truth.json"],
                           check=True, capture_output=True)
            subprocess.run([sys.executable, str(COLLECT), "--days", "365", "--home", f"{tmp}/home", "--out", f"{tmp}/out.json"],
                           check=True, capture_output=True)
            cls.truth = json.loads(Path(f"{tmp}/truth.json").read_text())
            cls.samples = [s for p in json.loads(Path(f"{tmp}/out.json").read_text())["corrections"]["by_project"]
                           for s in p["samples"]]

    def flagged(self, sessions):
        return [s for s in self.samples if s["flagged"] and s["id"] in sessions]

    def test_planted_bug_reaches_the_threshold(self):
        sessions = self.truth["planted"]["same-bug"]["sessions"]
        flagged = self.flagged(sessions)
        self.assertGreaterEqual(len(flagged), 3)
        self.assertGreaterEqual(len({s["id"] for s in flagged}), 2)
        self.assertIn("还是不行，删掉一笔交易以后小组件的余额还是旧的。", [s["text"] for s in flagged])

    def test_two_different_bugs_stay_under_it(self):
        flagged = self.flagged(self.truth["traps"]["two-bugs"])
        self.assertEqual(len(flagged), 2)
        self.assertEqual(len({s["id"] for s in flagged}), 2)


if __name__ == "__main__":
    unittest.main()
