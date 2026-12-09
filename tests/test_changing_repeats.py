"""A request worded the same each week but about a new topic each time is ordinary work, not a repeat to automate."""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "plugins/second-look/skills/second-look/scripts"))
import collect  # noqa: E402

NOW = dt.datetime.now(dt.timezone.utc)


def rows(openers, weekday_step=7):
    return [{"source": "claude_code", "session": f"s{i}-{abs(hash(text))}", "start": NOW - dt.timedelta(days=weekday_step * (len(openers) - i)),
             "first": text, "unattended": False, "skilled": False, "project": "notes", "category": "writing",
             "setups": [], "parallel": False, "repeat_of": 0} for i, text in enumerate(openers)]


NEWSLETTER = [f"Write the intro for this Friday's beta newsletter. This week's topic is {topic}. Keep it under 120 words."
              for topic in ("the savings goals redesign", "how we keep bank logins safe", "the android widget",
                            "what testers asked for in March", "the new bill reminders")]
SUMMARY = ["Summarize what changed in the weekly notes folder since last Monday and list the open questions for the team sync."] * 5


class ChangingRepeatsTests(unittest.TestCase):
    def test_new_topic_each_week_is_not_a_repeat(self):
        out = collect.automation_summary(rows(NEWSLETTER), NOW - dt.timedelta(days=365))
        self.assertEqual(out["repeats"], [])
        [group] = out["changing_repeats"]
        self.assertEqual(group["times"], 5)
        self.assertIn("bill reminders", group["changes"][-1])

    def test_same_request_each_week_stays_a_repeat(self):
        out = collect.automation_summary(rows(SUMMARY), NOW - dt.timedelta(days=365))
        self.assertEqual([r["times"] for r in out["repeats"]], [5])
        self.assertEqual(out["changing_repeats"], [])

    def test_one_varied_request_does_not_make_the_group_changing(self):
        varied = SUMMARY[:4] + ["Summarize what changed in the weekly notes folder since last Monday and list the open questions "
                                "for the team sync, plus the launch checklist status."]
        out = collect.automation_summary(rows(varied), NOW - dt.timedelta(days=365))
        self.assertEqual([r["times"] for r in out["repeats"]], [5])


if __name__ == "__main__":
    unittest.main()
