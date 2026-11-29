import contextlib
import datetime as dt
import io
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins/second-look/skills/second-look/scripts"))
import schedule


class ScheduleTests(unittest.TestCase):
    def test_return_to_first_report_and_opt_in(self):
        with tempfile.TemporaryDirectory() as folder, patch.multiple(
            schedule, DIR=folder, STATE=str(Path(folder) / "schedule.json"),
            PROFILE=str(Path(folder) / "profile.md"),
        ), patch.object(schedule, "job_off"):
            def run(day, *args):
                date = dt.date.fromisoformat(day)
                with patch.object(schedule, "today", return_value=date), patch.object(sys, "argv", ["schedule.py", *args]):
                    with contextlib.redirect_stdout(io.StringIO()):
                        schedule.main()
                return schedule.status(schedule.load())["next_due"]

            self.assertIsNone(run("2026-11-01", "reviewed"))

            opt_in = ("set", "--days", "14", "--method", "app")
            self.assertEqual(run("2026-11-28", *opt_in), "2026-12-12")
            self.assertEqual(schedule.load()["last_review"], "2026-11-01")

            self.assertEqual(run("2026-12-01", *opt_in), "2026-12-12")
            self.assertEqual(run("2026-12-12", "reviewed"), "2026-12-26")
