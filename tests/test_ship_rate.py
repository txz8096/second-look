"""The rate behind an unchecked-ship card: of the sessions that shipped code, how many checked before every ship."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "plugins/second-look/skills/second-look/scripts"))
import collect  # noqa: E402


def walk(*steps):
    return collect.agent_checks(list(steps))


class ShipRateTests(unittest.TestCase):
    def test_a_commit_after_a_check_is_a_checked_ship(self):
        r = walk(("edit", "a.ts"), ("check", "npm test"), ("ship", "git commit"))
        self.assertTrue(r["shipped"])
        self.assertEqual(r["unchecked_ships"], 0)

    def test_a_push_with_edits_unchecked_is_an_unchecked_ship(self):
        r = walk(("edit", "a.ts"), ("prompt", "Looks fine. Commit and push it."), ("ship", "git push"))
        self.assertTrue(r["shipped"])
        self.assertEqual(r["unchecked_ships"], 1)

    def test_a_go_ahead_without_a_ship_word_ships_nothing(self):
        r = walk(("edit", "a.ts"), ("check", "npm test"), ("prompt", "Perfect."))
        self.assertFalse(r["shipped"])

    def test_a_ship_with_no_edit_in_the_session_isnt_shipping_code(self):
        self.assertFalse(walk(("prompt", "push it"), ("ship", "git push"))["shipped"])

    def test_summary_counts_sessions(self):
        base = {"source": "claude_code", "start": __import__("datetime").datetime(2026, 12, 1), "first": "x",
                "unchecked_samples": [], "session": "s"}
        rows = [{**base, **walk(("edit", "a"), ("check", "t"), ("ship", "git commit"))},
                {**base, **walk(("edit", "a"), ("ship", "git push"))},
                {**base, **walk(("edit", "a"), ("check", "t"))}]
        out = collect.checks_summary(rows)
        self.assertEqual((out["shipped_checked"], out["sessions_shipped"], out["sessions_with_edits"]), (1, 2, 3))


if __name__ == "__main__":
    unittest.main()
