"""The Habits page's "since your last report" numbers: the collector works them out in one place, from the weekly cube."""
import datetime as dt
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "plugins/second-look/skills/second-look"
sys.path.insert(0, str(SKILL / "scripts"))
import collect  # noqa: E402

TODAY = dt.date(2026, 10, 25)          # a Sunday
LAST_REPORT = "2026-10-12"             # the Monday two weeks before: 14 days since the last report
FIRST_DAY = dt.date(2026, 8, 3)        # ten weeks before the last report


def cube(days):
    """Weekly cube rows from {(date, app): counts}, with the daily totals the collector saves."""
    weeks = {}
    for (date, app), counts in days.items():
        week = (date - dt.timedelta(days=date.weekday())).isoformat()
        row = weeks.setdefault((week, app), {"week": week, "source": app, "category": "build", "project": "", "days": []})
        row["days"].append({"date": date.isoformat(), **counts})
        for key, n in counts.items():
            row[key] = row.get(key, 0) + n
    return list(weeks.values())


def every_day(first, last, app="claude_code", **counts):
    return {(first + dt.timedelta(days=i), app): dict(counts) for i in range((last - first).days + 1)}


# Before the last report: 70 days, 2 sessions a day. Since: 14 days, 3 sessions a day.
BEFORE = dict(sessions=2, prompts=20, briefable=2, briefed=1, corrections=2, restarts=0, retyped=1, refinements=4,
              build=1, checked=1, metered=2, usage=1000, long_usage=300, logged=2)
SINCE = dict(sessions=3, prompts=30, briefable=2, briefed=1, corrections=3, restarts=1, retyped=0, refinements=6,
             build=1, checked=0, metered=3, usage=1000, long_usage=600, logged=3)
START = dt.date.fromisoformat(LAST_REPORT)
NORMAL = cube({**every_day(FIRST_DAY, START - dt.timedelta(days=1), **BEFORE), **every_day(START, TODAY, **SINCE)})


class SinceLastReport(unittest.TestCase):
    def test_normal_review_compares_new_sessions_with_every_earlier_one(self):
        out = collect.since_last_report(NORMAL, LAST_REPORT, TODAY)
        self.assertEqual(out["status"], "ok")
        self.assertEqual((out["from"], out["to"], out["before_from"]), (LAST_REPORT, "2026-10-25", "2026-08-03"))
        self.assertEqual((out["sessions_since"], out["sessions_before"]), (42, 140))
        m = out["metrics"]
        # a share: restarts out of sessions, 14 of 42 against 0 of 140
        self.assertEqual(m["restarts"], {"since": 0.3333, "before": 0.0, "sessions_since": 42, "sessions_before": 140,
                                         "can_compare": True, "direction": "up"})
        # a weekly average divides by the weeks on each side: 42 sessions in 2 weeks, 140 in 10
        self.assertEqual((m["sessions"]["since"], m["sessions"]["before"], m["sessions"]["direction"]), (21.0, 14.0, "up"))
        self.assertEqual((m["retyped"]["since"], m["retyped"]["before"], m["retyped"]["direction"]), (0.0, 7.0, "down"))
        # the same on both sides
        self.assertEqual((m["briefed"]["since"], m["briefed"]["before"], m["briefed"]["direction"]), (0.5, 0.5, "same"))
        self.assertEqual((m["corrections"]["since"], m["corrections"]["before"], m["corrections"]["direction"]), (0.1, 0.1, "same"))
        self.assertEqual((m["longshare"]["since"], m["longshare"]["before"], m["longshare"]["direction"]), (0.6, 0.3, "up"))
        # each habit rests on its own sessions: 14 build sessions since, 70 before
        self.assertEqual((m["checked"]["sessions_since"], m["checked"]["sessions_before"], m["checked"]["direction"]), (14, 70, "down"))

    def test_first_review_has_no_last_report(self):
        self.assertEqual(collect.since_last_report(NORMAL, None, TODAY), {"status": "first_review"})

    def test_too_few_sessions_since_the_last_report_draws_no_conclusion(self):
        rows = cube({**every_day(FIRST_DAY, START - dt.timedelta(days=1), **BEFORE),
                     **every_day(START, START + dt.timedelta(days=2), **SINCE)})        # 9 sessions since
        out = collect.since_last_report(rows, LAST_REPORT, TODAY)
        self.assertEqual((out["status"], out["sessions_since"], out["sessions_before"]), ("few_since", 9, 140))
        self.assertNotIn("metrics", out)

    def test_too_few_earlier_sessions_draws_no_conclusion(self):
        rows = cube({**every_day(START - dt.timedelta(days=4), START - dt.timedelta(days=1), **BEFORE),   # 8 sessions before
                     **every_day(START, TODAY, **SINCE)})
        out = collect.since_last_report(rows, LAST_REPORT, TODAY)
        self.assertEqual((out["status"], out["sessions_since"], out["sessions_before"]), ("few_before", 42, 8))
        self.assertNotIn("metrics", out)

    def test_a_report_made_less_than_7_days_after_the_last_one_compares_nothing(self):
        # 6 days after the last report, with 21 sessions since it: plenty of sessions, still too soon
        soon = (TODAY - dt.timedelta(days=6)).isoformat()
        out = collect.since_last_report(NORMAL, soon, TODAY)
        self.assertEqual(out, {"status": "too_soon", "from": soon, "to": TODAY.isoformat(), "days_since": 6})

    def test_7_days_after_the_last_report_is_enough(self):
        out = collect.since_last_report(NORMAL, (TODAY - dt.timedelta(days=7)).isoformat(), TODAY)
        self.assertEqual((out["status"], out["sessions_since"]), ("ok", 24))
        self.assertIn("metrics", out)

    def test_ten_sessions_on_each_side_is_enough(self):
        rows = cube({**every_day(START - dt.timedelta(days=5), START - dt.timedelta(days=1), **BEFORE),   # 10 before
                     **every_day(START, START + dt.timedelta(days=3), **SINCE)})                          # 12 since
        self.assertEqual(collect.since_last_report(rows, LAST_REPORT, TODAY)["status"], "ok")

    def test_one_habit_with_too_few_sessions_under_it_isnt_compared(self):
        # 42 sessions since, but only 14 days x 0 build sessions: checking has nothing to rest on
        since = dict(SINCE, build=0, checked=0)
        rows = cube({**every_day(FIRST_DAY, START - dt.timedelta(days=1), **BEFORE), **every_day(START, TODAY, **since)})
        m = collect.since_last_report(rows, LAST_REPORT, TODAY)["metrics"]
        self.assertEqual((m["checked"]["can_compare"], m["checked"]["direction"], m["checked"]["since"]), (False, None, None))
        self.assertTrue(m["restarts"]["can_compare"])

    def test_names_an_app_that_is_on_one_side_only(self):
        rows = cube({**every_day(FIRST_DAY, START - dt.timedelta(days=1), **BEFORE),
                     **every_day(START, TODAY, app="codex", **SINCE)})
        out = collect.since_last_report(rows, LAST_REPORT, TODAY)
        self.assertEqual((out["apps_only_since"], out["apps_only_before"]), (["codex"], ["claude_code"]))

    def test_a_week_saved_without_daily_totals_counts_on_its_monday(self):
        legacy = [{"week": "2026-08-03", "source": "chatgpt", "category": "build", "project": "", "sessions": 20, "prompts": 100}]
        out = collect.since_last_report(NORMAL + legacy, LAST_REPORT, TODAY)
        self.assertEqual(out["sessions_before"], 160)

    def test_small_differences_read_as_the_same(self):
        self.assertEqual(collect.differs("pts", 0.51, 0.50), "same")
        self.assertEqual(collect.differs("pts", 0.52, 0.50), "up")
        self.assertEqual(collect.differs("per10", 0.12, 0.124), "same")
        self.assertEqual(collect.differs("per10", 0.11, 0.12), "down")
        self.assertEqual(collect.differs("abs", 2.44, 2.36), "same")
        self.assertEqual(collect.differs("rel", 104, 100), "same")
        self.assertEqual(collect.differs("rel", 94, 100), "down")
        self.assertEqual(collect.differs("rel", 6.4, 6), "same")
        self.assertEqual(collect.differs("rel", 6.5, 6), "up")

    def test_the_collector_and_the_report_list_the_same_habits(self):
        """The report draws its charts from METRICS; the collector compares the same counts under the same ids."""
        template = (SKILL / "report-template.html").read_text()
        block = template[template.index("const METRICS = ["):template.index("// ---- chart groups")]
        charts = {m[0]: (m[1], None if m[2] == "null" else m[2].strip('"'))
                  for m in re.findall(r'\{id: "(\w+)",.*?num: "(\w+)", den: (null|"\w+")', block)}
        self.assertEqual(charts, {name: (num, den) for name, num, den, _, _ in collect.HABIT_METRICS})


if __name__ == "__main__":
    unittest.main()
