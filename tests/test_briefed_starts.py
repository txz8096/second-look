"""Synthetic data only: which first messages count as a brief, in English and in Chinese."""
import datetime as dt
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "plugins/second-look/skills/second-look/scripts"))
import collect
from history import HistoryStore
from projects import ProjectStore

# At least two of goal, background and what done looks like
CHINESE_BRIEFS = {
    "labeled, all three": "背景：我们是一个五个人的小团队，每周五要给客户发一份进度报告，现在全靠手工整理，经常漏掉已经完成的任务，客户问起来也说不清楚。"
                          "目标：写一个脚本，从任务表里读出本周完成的任务，按项目分组，生成一页可以直接发出去的报告。"
                          "完成的标准：运行一次就得到完整的报告，漏掉的任务数是零，格式和上周那份一致，周末没有更新时也不会报错。",
    "goal and background, dictated": "嗯，你可以帮我改一下这个店铺的首页吗？我想让第一次来的人很快看懂我们卖的是什么，现在很多用户看了一眼就走了，也不知道怎么下单。",
    "goal and done": "把报销表改成按月份汇总，为了月底对账的时候不用一行一行地翻。每个月一行，必须包括总金额、笔数和还没有报销的部分。",
    "background and done": "我们的活动页面目前在手机上要左右滑动才能看完整张价格表。改成一屏就能看完，最多三列，按钮不要被挡住，颜色保持原样。",
    "who it is for": "做一个给老人用的吃药提醒小程序，字要大，一天最多提醒三次，按一下就能记下来已经吃过了，家里人也可以在自己的手机上看到。",
    "traditional characters": "背景：我們的活動頁面在手機上要左右滑動才能看完整張價格表。目標：讓客人一眼就能比較三個方案，然後直接下單，不用再打電話來問。",
    "mixed with English": "我想给 landing page 加一个 pricing table，因为 freelancers 总是来问价格。用户主要在手机上看，所以必须 fit 在一个 phone screen 里，style 和现在的 cards 一样。",
}
CHINESE_NOT_BRIEFS = {
    "help me think, not what I want": "你帮我想十个可以拿来问客人的问题吧，用户访谈的时候会问到的那种，随便什么方向都行，有趣一点的更好，我等一下再从里面挑几个出来。",
    "go-ahead": "可以，照做",
    "short request": "帮我把这段话翻译成中文",
    "two cues but far too short": "我想改我的标题，格式不要变",
    "short with goal and background": "我想让我们的首页好看一点，用户更喜欢",
    "a plain question": "为什么每次只显示五条建议，系统是怎么规定的？",
    "long, but one cue": "你可以帮我看一看这个工具里面哪一些内容消耗了多少时间吗？然后生成一个报告，把每一步花掉的时间都列清楚，从多到少排下来给我看。",
    "long, only asks what it should do": "嗯，你可以帮我想一想接下来几年会有什么样的变化吗？我应该怎么样去准备，应该先学哪一些东西，然后再去学哪一些东西会比较合适呢？",
    "a long complaint": "最讨厌那种被打断了很多次的事情，并行做很多事，还要回头去找刚才做到哪里了，而且要重复跟进，感觉经常记不住，真的很累很累。",
}
# The same results as before Chinese counted
ENGLISH = {
    "Add a pricing table for freelancers to my site. I want visitors to compare the three plans at a glance. Done when it fits on a phone screen.": True,
    "I need a weekly report because our clients keep asking what we finished. Read the task sheet, group by project, and output one page.": True,
    "I want a pricing table on my site. Done when it fits on a phone screen.": False,
    "Why does this page only ever show five recommendations at once, and where in the code does that number come from? Look before you answer.": False,
    "fix the typo": False,
}


class BriefedStartTests(unittest.TestCase):
    def test_a_brief_written_in_chinese_counts(self):
        for name, text in CHINESE_BRIEFS.items():
            with self.subTest(name):
                self.assertTrue(collect.is_briefed(text))

    def test_chinese_requests_without_a_brief_do_not_count(self):
        for name, text in CHINESE_NOT_BRIEFS.items():
            with self.subTest(name):
                self.assertFalse(collect.is_briefed(text))

    def test_english_results_are_unchanged(self):
        for text, briefed in ENGLISH.items():
            with self.subTest(text):
                self.assertEqual(collect.is_briefed(text), briefed)

    def test_length_line(self):
        # 120 characters of English; a Chinese character counts as 3, so 40 of them
        cues = "我想要背景"
        self.assertTrue(collect.is_briefed(cues + "字" * 35))
        self.assertFalse(collect.is_briefed(cues + "字" * 34))
        english = "i want my "
        self.assertTrue(collect.is_briefed(english + "x" * 110))
        self.assertFalse(collect.is_briefed(english + "x" * 109))


class SavedHistoryTests(unittest.TestCase):
    """Every review counts each session whose log is still there again, so earlier weeks move to the new rule
    along with this one, with no step in COUNT_RULES."""

    def test_a_saved_chinese_session_is_counted_again(self):
        def session(briefed):
            agg = collect.Agg("codex")
            agg.add_prompt(dt.datetime(2026, 10, 12, 12, tzinfo=dt.timezone.utc), "s", CHINESE_BRIEFS["labeled, all three"])
            row = collect.sessions_of([agg])[0]
            return row if briefed is None else {**row, "briefed": briefed}
        with tempfile.TemporaryDirectory() as tmp:
            projects, path = ProjectStore(str(Path(tmp) / "projects.json")), str(Path(tmp) / "history.json")
            history = HistoryStore(path)
            self.assertEqual(history.update([session(False)], projects, collect.session_cube, rules=collect.COUNT_RULES)[0]["briefed"], 0)
            history.save()
            row = HistoryStore(path).update([session(None)], projects, collect.session_cube, rules=collect.COUNT_RULES)[0]
            self.assertEqual((row["briefable"], row["briefed"]), (1, 1))


if __name__ == "__main__":
    unittest.main()
