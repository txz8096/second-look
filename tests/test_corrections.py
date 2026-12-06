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
ENGLISH_PUSHBACK = ["No, that's not what I meant.", "Actually, use the other file", "you missed the footer"]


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


if __name__ == "__main__":
    unittest.main()
