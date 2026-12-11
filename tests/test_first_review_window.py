"""Synthetic data only: the first review reads the most recent 1,000 sessions and never less than 8 weeks,
cut on a Monday, and says how many older sessions remain (MEL-186)."""
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
import fake_histories as fake
from test_report_data import SCRIPTS, collect

NOW = dt.datetime(2026, 12, 10, 12, 0).astimezone()   # a Thursday
TODAY = NOW.date()


def back(days):
    return TODAY - dt.timedelta(days=days)


def per_day(count, days, first=1):
    """`count` sessions on each of `days` days, the newest `first` days ago."""
    return [back(d) for d in range(first, first + days) for _ in range(count)]


def window(days, **more):
    return collect.first_review_window({"claude_code": days, **more}, NOW)


class WindowRuleTests(unittest.TestCase):
    def test_fewer_than_1000_sessions_in_the_past_year_is_one_full_review(self):
        got = window(per_day(2, 300))                      # 600 sessions
        self.assertEqual((got["staged"], got["from"], got["sessions_in_past_year"]), (False, None, 600))
        self.assertNotIn("older", got)

    def test_exactly_1000_sessions_is_one_full_review(self):
        self.assertFalse(window(per_day(10, 100))["staged"])

    def test_cut_is_the_monday_of_the_week_holding_the_1000th_most_recent_session(self):
        # 10 a day for 300 days: the 1,000th most recent started 100 days ago, Tuesday Sep 1
        got = window(per_day(10, 300))
        self.assertTrue(got["staged"])
        self.assertEqual(got["from"], "2026-08-31")
        self.assertEqual(dt.date.fromisoformat(got["from"]).weekday(), 0)
        self.assertEqual(got["sessions_found"], 1010)      # Aug 31 to Dec 9: 101 days
        self.assertEqual(got["older"], {"sessions": 1990, "first": "2026-02-13", "last": "2026-08-30",
                                        "by_app": {"claude_code": 1990}})
        self.assertEqual(got["sessions_in_past_year"], 3000)

    def test_heavy_user_whose_1000_sessions_span_days_still_gets_8_weeks(self):
        # 100 a day: the 1,000th most recent started 10 days ago, but the window never starts later than
        # the Monday 8 weeks back, Oct 12
        got = window(per_day(100, 300))
        self.assertEqual(got["from"], "2026-10-12")
        self.assertGreaterEqual((TODAY - dt.date.fromisoformat(got["from"])).days, 56)
        self.assertEqual(got["sessions_found"], 5900)      # Oct 12 to Dec 9: 59 days
        self.assertEqual(got["older"], {"sessions": 24100, "first": "2026-02-13", "last": "2026-10-11",
                                        "by_app": {"claude_code": 24100}})

    def test_sessions_are_ranked_across_apps(self):
        got = collect.first_review_window({"claude_code": per_day(6, 300), "codex": per_day(4, 300)}, NOW)
        self.assertEqual((got["from"], got["older"]["sessions"]), ("2026-08-31", 1990))
        self.assertEqual(got["older"]["by_app"], {"claude_code": 1194, "codex": 796})

    def test_todays_sessions_are_read_but_never_move_the_cut(self):
        base = window(per_day(10, 300))
        got = window(per_day(10, 300) + [TODAY] * 25)
        self.assertEqual((got["from"], got["older"]), (base["from"], base["older"]))
        self.assertEqual(got["sessions_found"], base["sessions_found"] + 25)

    def test_sessions_older_than_a_year_are_not_counted(self):
        got = window(per_day(10, 300) + per_day(10, 50, first=366))
        self.assertEqual((got["sessions_in_past_year"], got["older"]["sessions"]), (3000, 1990))

    def test_no_stages_when_nothing_is_older_than_the_8_week_floor(self):
        # 1,500 sessions, all within the last 30 days: the 8-week window already holds every one
        got = window(per_day(50, 30))
        self.assertEqual((got["staged"], got["from"]), (False, None))


def noon(days_back):
    return dt.datetime.combine(dt.date.today() - dt.timedelta(days=days_back), dt.time(12)).astimezone()


def history(home, per_day_count, days):
    for d in range(1, days + 1):
        for i in range(per_day_count):
            fake.claude_code_log(home, f"s{d}-{i}", [(noon(d), fake.OPENER)], modified=noon(d))


def run(home, *args):
    out = subprocess.run([sys.executable, str(SCRIPTS / "collect.py"), "--home", str(home), *args],
                         capture_output=True, text=True)
    return out, (json.loads(out.stdout) if out.returncode == 0 else None)


def monday(day):
    return day - dt.timedelta(days=day.weekday())


class ScanTests(unittest.TestCase):
    def test_scan_dates_each_app_by_its_first_message_and_skips_helper_runs(self):
        with tempfile.TemporaryDirectory() as home:
            for write in (fake.claude_code, fake.codex, fake.cursor, fake.antigravity):
                write(home)
            # every log was written just now, as after a restore; the scan still dates it by its first entry
            starts = collect.session_starts(home, fake.T + dt.timedelta(days=1))
            old, day = fake.OLD.astimezone().date(), fake.T.astimezone().date()
            # real (began on the old day), again, scheduled, headless, and old itself
            self.assertEqual(sorted(starts["claude_code"]), [old, old, day, day, day])
            # Codex's two helper runs are left out, as the collector leaves them out
            self.assertEqual(sorted(starts["codex"]), [old, old, day, day, day])
            self.assertEqual(len(starts["cursor"]), 6)     # counts logs: the app's own copies go in the full read
            self.assertEqual(sorted(starts["antigravity"]), [old, old, day, day])

    def test_scan_reads_only_the_opening_lines_of_a_log(self):
        with tempfile.TemporaryDirectory() as home:
            turns = [(noon(3) + dt.timedelta(seconds=i), f"message {i}") for i in range(5000)]
            for name in ("a", "b"):
                fake.claude_code_log(home, name, turns)
            with mock.patch.object(collect.json, "loads", wraps=json.loads) as loads:
                starts = collect.session_starts(home, dt.datetime.now(dt.timezone.utc))
            self.assertEqual(starts["claude_code"], [noon(3).date()] * 2)
            self.assertLessEqual(loads.call_count, 2 * collect.HEAD_LINES)

    def test_a_log_untouched_for_over_a_year_is_not_opened(self):
        with tempfile.TemporaryDirectory() as home:
            fake.claude_code_log(home, "ancient", [(noon(500), fake.OPENER)], modified=noon(500))
            self.assertEqual(collect.session_starts(home, dt.datetime.now(dt.timezone.utc))["claude_code"], [])


class CollectorTests(unittest.TestCase):
    def test_first_review_reads_from_the_cut_and_reports_what_is_older(self):
        with tempfile.TemporaryDirectory() as home:
            history(home, 10, 150)                         # 1,500 sessions; the 1,000th most recent is 100 days back
            today = dt.date.today()
            cut = monday(today - dt.timedelta(days=100))
            in_window = ((today - cut).days) * 10          # the cut's day through yesterday
            out, plan = run(home, "--first-review-window")
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertEqual((plan["staged"], plan["from"], plan["sessions_found"]), (True, cut.isoformat(), in_window))
            self.assertEqual(plan["older"], {"sessions": 1500 - in_window,
                                             "first": (today - dt.timedelta(days=150)).isoformat(),
                                             "last": (cut - dt.timedelta(days=1)).isoformat(),
                                             "by_app": {"claude_code": 1500 - in_window}})
            self.assertNotIn("tools", plan)                # the window only: no session was read

            out, got = run(home, "--first-review")
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertEqual(got["preflight"]["from"], cut.isoformat())
            self.assertEqual(got["window_days"], (today - cut).days)
            self.assertEqual(got["tools"]["claude_code"]["sessions"], in_window)
            self.assertEqual(got["first_review"]["sessions_read"], in_window)
            self.assertEqual(got["first_review"]["older"], plan["older"])
            self.assertEqual(len(got["session_ids"]["claude_code"].split()), in_window)
            # the report's scope marks Claude Code's earlier weeks as not read, and leaves apps with nothing older alone
            scope = got["scope"]
            self.assertEqual(scope["first_review"], {"from": cut.isoformat(), "sessions_read": in_window, "older": plan["older"]})
            rows = {r["id"]: r for r in scope["sources"]}
            self.assertEqual((rows["claude_code"].get("cut"), rows["claude_code"].get("cut_reason")), (cut.isoformat(), "not_read"))
            self.assertNotIn("cut", rows["codex"])

    def test_history_pass_saves_only_the_window_on_a_staged_first_review(self):
        with tempfile.TemporaryDirectory() as home:
            history(home, 10, 150)
            state = Path(home) / ".second-look"
            out, got = run(home, "--first-review", "--trend", "--state-dir", str(state))
            self.assertEqual(out.returncode, 0, out.stderr)
            cut = monday(dt.date.today() - dt.timedelta(days=100))
            self.assertEqual(min(r["week"] for r in got["cube"]), cut.isoformat())
            self.assertEqual(sum(r["sessions"] for r in got["cube"]), got["first_review"]["sessions_read"])
            # the older sessions arrive when all history is read, and the window's sessions stay as they were
            out, full = run(home, "--all-history", "--trend", "--state-dir", str(state))
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertEqual(sum(r["sessions"] for r in full["cube"]), 1500)

    def test_under_1000_sessions_reads_the_year_and_all_history_for_the_trend(self):
        with tempfile.TemporaryDirectory() as home:
            history(home, 2, 120)                          # 240 sessions
            out, got = run(home, "--first-review")
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertFalse(got["first_review"]["staged"])
            self.assertNotIn("first_review", got["scope"])
            self.assertEqual(got["window_days"], 365)
            self.assertEqual(got["preflight"]["from"], (dt.date.today() - dt.timedelta(days=365)).isoformat())
            self.assertEqual(got["tools"]["claude_code"]["sessions"], 240)
            state = Path(home) / ".second-look"
            out, got = run(home, "--first-review", "--trend", "--state-dir", str(state))
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertTrue(got["preflight"]["all_history"])
            self.assertEqual(sum(r["sessions"] for r in got["cube"]), 240)

    def test_state_dir_still_refuses_a_plain_date_slice(self):
        with tempfile.TemporaryDirectory() as home:
            out, _ = run(home, "--days", "30", "--trend", "--state-dir", str(Path(home) / ".second-look"))
            self.assertNotEqual(out.returncode, 0)


class ReportTests(unittest.TestCase):
    """The report says what a first review of the most recent sessions read, and adding the older ones keeps its cards."""
    FIRST = {"staged": True, "from": "2026-10-05", "sessions_read": 1240,
             "older": {"sessions": 3912, "first": "2025-12-12", "last": "2026-10-04", "by_app": {"claude_code": 3912}}}
    LINE = ("This review reads your most recent 1,240 sessions, from Oct 5 to Dec 10. About 3,912 older sessions from the "
            "past year weren’t read. To add them, ask Second Look to “read my older sessions”. Charts and 4-week numbers "
            "run through Dec 6, the end of the last full week, and skills were checked on Dec 10.")

    def problems(self, line, first):
        check = __import__("test_report_data").check
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "evidence.json"
            path.write_text(json.dumps({"first_review": first, "preflight": {}, "session_ids": {}}))
            html = f'<div id="overview" data-history="full"><p class="def report-span">{line}</p></div>'
            return check.first_review_problems(html, [str(path)])

    def test_coverage_line_must_give_the_count_read_and_the_older_sessions_left(self):
        self.assertEqual(self.problems(self.LINE, self.FIRST), [])
        year = "This review reads your sessions from Oct 5 to Dec 10. Charts and 4-week numbers run through Dec 6."
        self.assertEqual(len(self.problems(year, self.FIRST)), 1)
        self.assertEqual(len(self.problems(self.LINE.replace("1,240", "1,000"), self.FIRST)), 1)

    def test_a_review_of_the_whole_year_keeps_the_usual_line(self):
        year = "This review reads your sessions from Dec 10, 2025 to Dec 10, 2026."
        self.assertEqual(self.problems(year, {"staged": False, "from": None}), [])
        self.assertEqual(self.problems(year, None), [])

    def test_coverage_form_check_accepts_the_most_recent_sessions_line(self):
        check = __import__("test_report_data").check
        html = f'<div id="overview" data-history="full"><p class="def report-span">{self.LINE}</p></div>const END = "2026-11-30";'
        record = {"review": {"date": "2026-12-10", "window": ["2026-10-05", "2026-12-10"]}}
        self.assertEqual(check.coverage_problems(html, record), [])

    def test_adding_older_sessions_keeps_the_first_reports_cards_first_and_word_for_word(self):
        content = __import__("test_report_data").module("report_content")
        card = lambda name, title="t": {"id": name, "title": title, "summary": "s"}
        first = {"recommendations": {"cards": [card("p-a"), card("p-b")]}}
        both = lambda *cards: {"recommendations": {"cards": list(cards)}}
        self.assertEqual(content.kept_card_problems(both(card("p-a"), card("p-b"), card("p-new")), first), [])
        reworded = content.kept_card_problems(both(card("p-a"), card("p-b", "a sharper title"), card("p-new")), first)
        self.assertEqual(len(reworded), 1)
        self.assertIn("p-b differs from the first report in title", reworded[0])
        moved = content.kept_card_problems(both(card("p-new"), card("p-a"), card("p-b")), first)
        self.assertEqual(len(moved), 2)
        self.assertIn("it is at position 1", moved[0])
        missing = content.kept_card_problems(both(card("p-a")), first)
        self.assertIn("p-b belongs here, but it is missing", missing[0])


if __name__ == "__main__":
    unittest.main()
