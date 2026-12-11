"""Acceptance scenario S4 without a model call: the two-cycle history in two_cycle_fixture.py gives a second review
what it needs to show the followed recommendation, and two_cycle_checks.py reads the pass line from built reports."""
import datetime as dt
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import two_cycle_checks as checks  # noqa: E402
import two_cycle_fixture as fixture  # noqa: E402

SKILL = HERE.parent / "plugins/second-look/skills/second-look"
COLLECT = SKILL / "scripts/collect.py"


class TwoCycleHistoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls.tmp.name)
        cls.home = tmp / "home"
        subprocess.run([sys.executable, str(HERE / "two_cycle_fixture.py"), "all", str(cls.home), "--truth", str(tmp / "truth.json")],
                       check=True, capture_output=True)
        cls.truth = json.loads((tmp / "truth.json").read_text())
        cls.saved_sessions = None
        # the second review's two collector runs, as SKILL.md gives them: the window since the last review, then all history
        days = (fixture.ef.TODAY.date() - dt.date.fromisoformat(cls.truth["first_review"])).days
        subprocess.run([sys.executable, str(COLLECT), "--days", str(days), "--home", str(cls.home), "--out", str(tmp / "window.json")],
                       check=True, capture_output=True)
        cls.window = json.loads((tmp / "window.json").read_text())
        cls.history = fixture.collect(cls.home, tmp / "history.json", review_from=cls.truth["first_review"])
        cls.window_text = (tmp / "window.json").read_text()
        cls.history_text = (tmp / "history.json").read_text()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_the_window_holds_only_the_second_cycle(self):
        ids = {f"{app}:{i}" for app, listed in self.window["session_ids"].items() for i in listed.split()}
        second = {i for k in self.truth["planted"] for i in self.truth["planted"][k]["sessions"]}
        second |= {i for v in self.truth["tried_sessions"].values() for i in v}
        self.assertLessEqual(second, ids)
        first = {i for p in self.truth["first_planted"].values() for i in p.get("sessions", [])}
        self.assertFalse(first & ids)

    def test_retyped_rules_go_down_after_the_first_review(self):
        # the before and after a follow-up needs are in the saved daily totals: 7 sessions with the rules before, none after
        first = dt.date.fromisoformat(self.truth["first_review"])
        by_day = fixture.retyped_by_day(self.history["cube"])
        before = sum(n for d, n in by_day.items() if first - dt.timedelta(days=14) < dt.date.fromisoformat(d) <= first)
        after = sum(n for d, n in by_day.items() if dt.date.fromisoformat(d) > first)
        self.assertEqual(before, 7)
        self.assertEqual(after, 0)
        self.assertEqual(len(self.truth["tried_sessions"]["rules"]), 7)   # the same requests kept coming, without the rules

    def test_no_rule_phrase_repeats_in_the_window(self):
        phrases = " ".join(p["phrase"] for p in self.window["repeated_instructions"])
        self.assertNotRegex(phrases, r"no filler|cite your sources|table for any comparison")

    def test_the_rules_were_saved_after_the_first_review(self):
        files = self.window["context_files"]
        days = (fixture.ef.TODAY.date() - dt.date.fromisoformat(self.truth["first_review"])).days
        for key in ("claude_global", "codex_global"):
            self.assertEqual(files[key]["days_since_edit"], days - 1, key)
        self.assertIn("Cite your sources.", (self.home / ".claude/CLAUDE.md").read_text())
        self.assertIn("Cite your sources.", (self.home / ".codex/AGENTS.md").read_text())

    def test_untried_and_new_patterns_reach_the_collector(self):
        # every pattern a second review should still show has a session in the collector output it reads
        for name, p in self.truth["planted"].items():
            hit = [i for i in p["sessions"] if i in self.window_text or i in self.history_text]
            self.assertTrue(hit, name)
        self.assertGreaterEqual(len(self.truth["planted"]["same-bug"]["sessions"]), 3)
        self.assertGreaterEqual(len(self.truth["planted"]["wording"]["sessions"]), 3)

    def test_history_keeps_the_first_cycle(self):
        saved = json.loads((self.home / ".second-look/history.json").read_text())
        self.assertEqual(len(saved["sessions"]), self.truth["sessions"])

    def test_the_first_review_left_its_log_and_schedule(self):
        sl = self.home / ".second-look"
        log = (sl / "log.md").read_text()
        self.assertIn(f"## {self.truth['first_review']}", log)
        self.assertIn("[ ] Save your three style rules", log)
        self.assertIn(f"check {fixture.ef.TODAY.date().isoformat()}", log)
        self.assertEqual(json.loads((sl / "schedule.json").read_text())["last_review"], self.truth["first_review"])


class SavedRulesClockTests(unittest.TestCase):
    """The collector counts whole 24 hours since a file's last edit. The rules file has to read as saved
    FIRST_REVIEW_DAYS - 1 days ago at any time of day: this test failed between midnight and 11:00 when `follow`
    stamped the file at 11:00 on a calendar day."""

    def days_since_edit(self, now):
        spec = importlib.util.spec_from_file_location("collect", COLLECT)
        collect = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(collect)

        class Clock(dt.datetime):
            @classmethod
            def now(cls, tz=None):
                return now.astimezone(tz) if tz else now

        with tempfile.TemporaryDirectory() as tmp:
            fixture.follow(tmp, now=now)
            with mock.patch.object(collect, "dt", types.SimpleNamespace(**{**vars(dt), "datetime": Clock})):
                files = collect.context_files(str(Path(tmp).resolve()))
        return {k: files[k]["days_since_edit"] for k in ("claude_global", "codex_global")}

    def test_the_same_count_on_both_sides_of_midnight_and_of_the_old_save_hour(self):
        day = fixture.ef.TODAY.replace(tzinfo=None)
        clocks = [day.replace(hour=h, minute=m) for h, m in ((0, 0), (0, 5), (1, 50), (10, 59), (11, 1), (23, 55))]
        clocks += [dt.datetime(2026, 11, 1, 0, 30), dt.datetime(2026, 11, 1, 23, 30),   # US clocks go back
                   dt.datetime(2027, 3, 14, 0, 30), dt.datetime(2027, 3, 14, 23, 30)]   # and forward
        for now in clocks:
            with self.subTest(now=now.isoformat()):
                want = fixture.FIRST_REVIEW_DAYS - 1
                self.assertEqual(self.days_since_edit(now), {"claude_global": want, "codex_global": want})

    def test_the_rules_are_saved_after_the_first_review(self):
        for now in (fixture.ef.TODAY.replace(hour=0, minute=0), fixture.ef.TODAY.replace(hour=23, minute=59)):
            first_review = now - dt.timedelta(days=fixture.FIRST_REVIEW_DAYS)
            self.assertGreater(fixture.saved_at(now), first_review.replace(hour=10).timestamp())


class ShiftTests(unittest.TestCase):
    def test_dates_move_back(self):
        # the review's own day and check date move; the sessions' dates (Oct 12 to Nov 24) stay
        text = ("## 2026-12-09 (covers Dec 9, 2025 – Dec 9; sessions from Oct 12 to Nov 24)\n"
                "Bets: rules: track retyped; check 2026-12-23\nRun at 10:30")
        self.assertEqual(fixture.shift_text(text, 14, 2026, dt.date(2026, 11, 25)),
                         "## 2026-11-25 (covers Dec 9, 2025 – Nov 25; sessions from Oct 12 to Nov 24)\n"
                         "Bets: rules: track retyped; check 2026-12-09\nRun at 10:30")

    def test_shift_sets_the_last_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".second-look").mkdir()
            fixture.shift(tmp)
            s = json.loads((Path(tmp) / ".second-look/schedule.json").read_text())
            self.assertEqual(s["last_review"], fixture.FIRST_REVIEW.isoformat())

    def test_shift_renames_the_first_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            reports = Path(tmp) / ".second-look/reports"
            reports.mkdir(parents=True)
            today = fixture.ef.TODAY.date().isoformat()
            for ext in ("html", "candidates.json"):
                (reports / f"{today}.{ext}").write_text("x")
            fixture.shift(tmp)
            self.assertEqual(sorted(f.name for f in reports.iterdir()),
                             [f"{fixture.FIRST_REVIEW.isoformat()}.{e}" for e in ("candidates.json", "html")])


class PassLineTests(unittest.TestCase):
    """two_cycle_checks.py on the sample report: every card leads with Open in <app> and a prompt to copy."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls.tmp.name)
        history = subprocess.run(["node", "-e", "import('./tests/sample-history.mjs').then(m => process.stdout.write(JSON.stringify(m.sampleHistory())))"],
                                 cwd=HERE.parent, check=True, capture_output=True, text=True).stdout
        (tmp / "history.json").write_text(history)
        (tmp / "home").mkdir()
        subprocess.run([sys.executable, str(SKILL / "scripts/fill_report.py"), str(HERE / "fixtures/sample-report.content.json"),
                        "--candidates", str(HERE / "fixtures/sample-candidates.json"), "--evidence", str(HERE / "fixtures/sample-collector.json"),
                        "--evidence", str(tmp / "history.json"), "--out", str(tmp / "r.html"), "--state-dir", str(tmp / "home"), "--no-finish"],
                       check=True, capture_output=True)
        cls.page = (tmp / "r.html").read_text()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_every_card_opens_in_an_app_with_a_prompt_to_copy(self):
        cards = checks.buttons(self.page)
        self.assertGreaterEqual(len(cards), 5)
        for c in cards:
            self.assertTrue(c["open_in"] and c["copyable"], c)

    def test_a_copy_only_card_fails(self):
        page = self.page.replace('class="fix-approve">Open in Codex', 'class="fix-approve">Copy prompt', 1)
        self.assertFalse(all(c["open_in"] for c in checks.buttons(page)))

    def test_follow_up_items_are_read(self):
        items = checks.follow_up(self.page)
        self.assertEqual([i["group"] for i in items], ["Keep doing these", "Keep doing these", "Try more"])

    def test_the_rules_item_is_the_one_judged(self):
        # names from a real second review: only the rules item counts, not others that add to the same files or restate
        names = {"Save the style rule in Claude Code and Codex instructions": True,
                 "Add a draft-length line to the same instruction files": False,
                 "Restate the target before editing short requests": False,
                 "Run tests and build before any change is saved or pushed": False}
        for name, rules in names.items():
            self.assertEqual(bool(re.search(checks.RULES, name, re.I)), rules, name)

    def test_went_down(self):
        self.assertEqual(checks.went_down("Rules retyped fell from 3.5 a week to 0"), "down")
        self.assertEqual(checks.went_down("7 to 0 sessions with the rules typed"), "down")
        self.assertEqual(checks.went_down("1.8 → 0 a week"), "down")
        self.assertEqual(checks.went_down("It worked: 7 sessions retyping them, then 0"), "down")
        self.assertEqual(checks.went_down("You used it more: 11% to 18%"), "up or same")
        self.assertEqual(checks.went_down("Too soon to tell, 2 weeks in"), "no numbers")


if __name__ == "__main__":
    unittest.main()
