"""Synthetic data only: which follow-up messages count as corrections, in English and in Chinese."""
import datetime as dt
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import fake_histories as fake
from test_report_data import collect

# Pushback on what the AI produced, the way people type or dictate it in Chinese
CHINESE_PUSHBACK = [
    "还要改",
    "没有显示",
    "这个热力图不好，可以用之前的claude原生的stats图吗",
    "这个heat map太难看了，请按照github 的热力图来改。",
    "不对",
    "还是不行",
    "嗯，还是没有显示出来",
    "你理解错了，我要的是周视图",
    "错了，应该是三轮",
    "页面打不开了",
    "又报错了",
    "我刚才说过不要加边框",
    "不是我想要的",
]
# Follow-ups that ask for something new, refine, or answer, and push back on nothing
NEUTRAL = [
    "先改一下",
    "看到了",
    "make the images larger",
    "Commit and push",
    "还要改一下标题",
    "什么口吻对不对，估算靠不靠谱这一类的东西，我觉得也是",
    "检查一下 Wonder 里有没有画板需要更新",
    "这样好不好？",
    "不好意思，我刚才没说清楚",
    "如果不行就先跳过",
    "没错，就这样",
    "我觉得这个写的挺好的",
    "翻译成中文",
    "先不删",
]
ENGLISH_PUSHBACK = ["No, that's not what I meant.", "That’s not what I meant, use the April numbers", "Actually, use the other file", "you missed the footer"]
# English pushback that doesn't lead the message, the way it comes out when dictated
ENGLISH_MIDWAY = [
    "Why is this navigation thing in the bottom right side? The hovering navigation is not working",
    "So, in the browser, this report doesn't work very well.",
    "The chart still doesn't show up on the overview",
    "Hmm, the images are not showing",
    "I opened the localhost, but there is an error and that's not a landing page.",
    "Oh, this part is wrong. It should show the border of this panel",
    "I think the logic is wrong.",
    "i can still see the light shadow border of the svg, can you remove that",
    "This heat map is ugly, follow the GitHub one",
    "the layout looks off on mobile",
    "Same error again",
    "Nothing changed after the reload",
    "the build is broken now",
    "It's still not fixed",
    "in mobile it’s buggy… when I expand a section, the side panel opens",
    "The hover menu isn’t working on Safari",
    "the chart doesn’t show up after the reload",
    "The menu is still buggy on Safari",
]
# English follow-ups that only contain the words
ENGLISH_NEUTRAL = [
    "make the images larger",
    "Commit and push",
    "If it doesn't work, try the other port",
    "I'm confused by what looks wrong for the first-time reader.",
    "I still want the button to be a capsule",
    "I'm still not sure which option to pick",
    "Keep error toasts",
    "all of the things are working like I can see",
    "I'm still working on the feedback",
    "make sure this is showing consistent dates",
    "If it's buggy, roll it back",
    "If it’s buggy, roll it back",
    "If it doesn’t work, try the other port",
    "if it is buggy on Safari, skip that browser",
    "Rewrite the buggy helper as a pure function",
]


class CorrectionWordingTests(unittest.TestCase):
    def test_chinese_pushback_counts_as_correction(self):
        for text in CHINESE_PUSHBACK:
            with self.subTest(text=text):
                self.assertTrue(collect.CORRECTION.search(text))

    def test_neutral_follow_ups_are_not_flagged(self):
        for text in NEUTRAL:
            with self.subTest(text=text):
                self.assertFalse(collect.CORRECTION.search(text))
                self.assertFalse(collect.PUSHBACK.search(text))

    def test_english_corrections_unchanged(self):
        for text in ENGLISH_PUSHBACK:
            with self.subTest(text=text):
                self.assertTrue(collect.CORRECTION.search(text))
        # English wording still has to lead the message
        self.assertFalse(collect.CORRECTION.search("I think there is no need for that"))

    def test_english_pushback_anywhere_counts(self):
        for text in ENGLISH_MIDWAY:
            with self.subTest(text=text):
                self.assertTrue(collect.CORRECTION.search(text))

    def test_english_neutral_follow_ups_are_not_flagged(self):
        for text in ENGLISH_NEUTRAL:
            with self.subTest(text=text):
                self.assertFalse(collect.CORRECTION.search(text))
                self.assertFalse(collect.PUSHBACK.search(text))

    def test_session_counts_and_flags_chinese_corrections(self):
        start = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)
        turns = [(start, fake.OPENER)] + [(start + dt.timedelta(minutes=i + 1), t)
                                          for i, t in enumerate(["还要改", "先改一下", "这个heat map太难看了", "看到了"])]
        with tempfile.TemporaryDirectory() as home:
            fake.claude_code_log(home, "zh", turns)
            agg = collect.claude_code(home, start - dt.timedelta(days=1))
            (row,) = collect.sessions_of([agg])
        self.assertEqual(row["corrections"], 2)
        self.assertEqual([flag for _, flag in row["followups"]], [True, False, True, False])


# The same bug fixed again and again, across two sessions in one project. Synthetic wording in the
# shape of a real case: a report's corner navigation and some Habits numbers kept "not working".
REPEATED_BUG = [
    [(0, "Install the report and open it. Check the corner navigation and the Habits numbers."),
     (5, "The navigation in the bottom right is not working"),
     (12, "还是不行，右下角的导航点了没反应"),
     (20, "Habits 的数字没有显示")],
    [(0, "Let's look at the report again in the design file."),
     (6, "又坏了，导航还是没有反应"),
     (14, "It's still not fixed, the Habits numbers are blank again")],
]
# One session with one ordinary correction
ONE_CORRECTION = [(0, "Draft the release notes for this week's changes. Keep them to five bullets."),
                  (4, "No, that's not what I meant. Group them by app."),
                  (9, "看到了")]


class RepeatedBugFixtureTests(unittest.TestCase):
    """SKILL.md "What they keep correcting" keeps a group at 3+ corrections across at least 2 sessions.
    The collector's numbers per project are what that threshold is read against."""

    def summary(self, sessions):
        start = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=2)
        with tempfile.TemporaryDirectory() as home:
            for n, turns in enumerate(sessions):
                at = start + dt.timedelta(hours=n * 6)
                fake.claude_code_log(home, f"s{n}", [(at + dt.timedelta(minutes=m), t) for m, t in turns])
            agg = collect.claude_code(home, start - dt.timedelta(days=1))
            return collect.corrections_summary(collect.sessions_of([agg]))

    def test_repeated_bug_reaches_the_threshold(self):
        (project,) = self.summary(REPEATED_BUG)["by_project"]
        self.assertEqual(project["flagged"], 5)
        self.assertEqual(project["flagged_sessions"], 2)
        flagged = [s["text"] for s in project["samples"] if s["flagged"]]
        self.assertIn("又坏了，导航还是没有反应", flagged)

    def test_one_ordinary_correction_stays_below_it(self):
        (project,) = self.summary([ONE_CORRECTION])["by_project"]
        self.assertEqual(project["flagged"], 1)
        self.assertEqual(project["flagged_sessions"], 1)
        self.assertFalse(project["flagged"] >= 3 and project["flagged_sessions"] >= 2)


class GoAheadOrderTests(unittest.TestCase):
    """In a long history, go-aheads ("Thanks, commit it.") from long sessions pushed quiet corrections out of the samples."""

    def test_go_aheads(self):
        sys.path.insert(0, str(Path(__file__).parent.parent / "plugins/second-look/skills/second-look/scripts"))
        import collect
        for text in ["Thanks.", "Commit it.", "Looks right.", "Next part, please.", "Fine by me.", "好的", "继续"]:
            self.assertTrue(collect.is_go_ahead(text), text)
        for text in ["shorter", "It's 'money left to spend' everywhere, same as the app.", "还是不行", "Go ahead and fix that too.",
                     "No, use the blue from the app icon."]:
            self.assertFalse(collect.is_go_ahead(text), text)

    def test_quiet_correction_comes_before_go_aheads_from_longer_sessions(self):
        sys.path.insert(0, str(Path(__file__).parent.parent / "plugins/second-look/skills/second-look/scripts"))
        import collect
        at = dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc)
        long = [{"project": "docs", "prompts": 9, "start": at + dt.timedelta(hours=i), "source": "claude_code", "session": f"long-{i}",
                 "followups": [("Thanks.", False), ("Commit it.", False)]} for i in range(30)]
        quiet = {"project": "docs", "prompts": 3, "start": at, "source": "claude_code", "session": "quiet",
                 "followups": [("It's 'money left to spend' everywhere, same as the app.", False)]}
        out = collect.corrections_summary(long + [quiet], total=5)
        texts = [s["text"] for p in out["by_project"] for s in p["samples"]]
        self.assertEqual(texts[0], "It's 'money left to spend' everywhere, same as the app.")


if __name__ == "__main__":
    unittest.main()
