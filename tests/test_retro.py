"""retro.py lists the projects a retro card offers, from the collector's weekly cube."""
import datetime as dt
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "plugins/second-look/skills/second-look/scripts"
sys.path.insert(0, str(SCRIPTS))
import retro  # noqa: E402

TODAY = dt.date(2026, 12, 6)


def cube(project, days, source="claude_code", label=None):
    """Weekly cube rows for one project. days: [(days before today, sessions, corrections, restarts)]."""
    weeks = {}
    for back, sessions, corrections, restarts in days:
        date = TODAY - dt.timedelta(days=back)
        week = (date - dt.timedelta(days=date.weekday())).isoformat()
        row = weeks.setdefault(week, {"week": week, "source": source, "category": "build", "project": project,
                                      "sessions": 0, "corrections": 0, "restarts": 0, "unattended": 0, "days": []})
        day = {"date": date.isoformat(), "sessions": sessions, "corrections": corrections, "restarts": restarts, "unattended": 0}
        row["days"].append(day)
        for k in ("sessions", "corrections", "restarts"):
            row[k] += day[k]
        if label:
            row["project_label"] = label
    return list(weeks.values())


def steady(sessions_per_day, every, span, corrections=0, restarts=0, start=0):
    """One entry every `every` days for `span` days, starting `start` days ago and going back."""
    return [(start + d, sessions_per_day, corrections, restarts) for d in range(0, span, every)]


class PickTests(unittest.TestCase):
    def pick(self, rows, state=None):
        return retro.pick(rows, state or {}, TODAY)

    def test_needs_ten_sessions_over_two_weeks(self):
        short = cube("p-short", steady(2, 1, 6))                      # 12 sessions in 6 days
        few = cube("p-few", steady(1, 3, 27))                          # 9 sessions over 4 weeks
        ok = cube("p-ok", steady(1, 2, 30))                            # 15 sessions over 4 weeks
        out = self.pick(short + few + ok)
        self.assertEqual([p["project"] for p in out["candidates"]], ["p-ok"])

    def test_no_project_passes_means_no_card(self):
        out = self.pick(cube("p-short", steady(2, 1, 6)))
        self.assertEqual(out["candidates"], [])

    def test_most_recent_session_first_whatever_the_corrections(self):
        rough_old = cube("p-rough", steady(1, 1, 20, corrections=2, start=16))   # stopped 16 days ago
        calm_now = cube("p-calm", steady(1, 1, 20))                              # active today
        middle = cube("p-mid", steady(1, 1, 20, corrections=1, start=3))
        out = self.pick(rough_old + calm_now + middle)
        self.assertEqual([p["project"] for p in out["candidates"]], ["p-calm", "p-mid", "p-rough"])
        self.assertEqual(out["candidates"][2]["per_session"], 2.0)
        self.assertNotIn("wound_down", out["candidates"][0])

    def test_same_last_day_more_sessions_first(self):
        small = cube("p-small", steady(1, 2, 20))
        big = cube("p-big", steady(2, 2, 20))
        out = self.pick(small + big)
        self.assertEqual([p["project"] for p in out["candidates"]], ["p-big", "p-small"])

    def test_at_most_five_candidates(self):
        rows = []
        for i in range(7):
            rows += cube(f"p-{i}", steady(1, 1, 20, start=i))
        out = self.pick(rows)
        self.assertEqual([p["project"] for p in out["candidates"]], [f"p-{i}" for i in range(5)])

    def test_only_recent_projects_and_the_last_90_days_count(self):
        old = cube("p-old", steady(1, 1, 20, start=40))               # nothing in the last 30 days
        mixed = cube("p-mixed", steady(1, 1, 20, start=100) + steady(1, 2, 8))  # only 4 sessions inside 90 days
        out = self.pick(old + mixed)
        self.assertEqual(out["candidates"], [])

    def test_unknown_project_never_picked(self):
        out = self.pick(cube("", steady(1, 1, 30, corrections=3)))
        self.assertEqual(out["candidates"], [])

    def test_sessions_across_apps_and_the_main_app(self):
        rows = cube("p", steady(1, 2, 30), source="codex") + cube("p", steady(1, 3, 30), source="claude_code")
        first = self.pick(rows)["candidates"][0]
        self.assertEqual(first["sessions"], 25)
        self.assertEqual(first["main_app"], "codex")
        self.assertEqual(first["apps"], {"codex": 15, "claude_code": 10})

    def test_unattended_sessions_dont_count(self):
        rows = cube("p", steady(1, 1, 20))
        for row in rows:
            for day in row["days"]:
                day["unattended"] = 1
        self.assertEqual(self.pick(rows)["candidates"], [])

    def test_label_comes_from_the_cube(self):
        out = self.pick(cube("proj-1", steady(1, 1, 20), label="Second Look"))
        self.assertEqual(out["candidates"][0]["label"], "Second Look")


class CooldownTests(unittest.TestCase):
    def test_cooling_down_until_ten_new_sessions(self):
        rows = cube("p-a", steady(1, 1, 30, corrections=1)) + cube("p-b", steady(1, 1, 20))
        state = {"projects": {"p-a": {"date": "2026-11-30", "sessions_total": 25, "sessions": 20, "per_session": 1.0}}}
        out = retro.pick(rows, state, TODAY)
        self.assertEqual([p["project"] for p in out["candidates"]], ["p-b"])
        self.assertEqual(out["cooling"], [{"project": "p-a", "label": "p-a", "new_sessions": 5}])

    def test_back_after_ten_new_sessions_with_the_last_numbers(self):
        rows = cube("p-a", steady(1, 1, 30, corrections=1))
        last = {"date": "2026-10-01", "sessions_total": 20, "sessions": 18, "per_session": 2.5}
        out = retro.pick(rows, {"projects": {"p-a": last}}, TODAY)
        self.assertEqual(out["candidates"][0]["project"], "p-a")
        self.assertEqual(out["candidates"][0]["last_suggested"], last)

    def test_cooldown_never_changes_other_projects(self):
        rows = cube("p-a", steady(1, 1, 30)) + cube("p-b", steady(1, 1, 30))
        state = {"projects": {"p-a": {"date": "2026-12-01", "sessions_total": 30, "sessions": 30, "per_session": 0}}}
        out = retro.pick(rows, state, TODAY)
        self.assertEqual([p["project"] for p in out["candidates"]], ["p-b"])


class CommandTests(unittest.TestCase):
    def run_script(self, *args):
        return subprocess.run([sys.executable, str(SCRIPTS / "retro.py"), *args], capture_output=True, text=True)

    def test_pick_then_mark_starts_the_cooldown(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / "run.json"
            run.write_text(json.dumps({"cube": cube("p-a", steady(1, 1, 30, corrections=1))}))
            args = ["--collector", str(run), "--state-dir", tmp, "--today", TODAY.isoformat()]
            first = self.run_script(*args)
            self.assertEqual(first.returncode, 0, first.stderr)
            self.assertEqual(json.loads(first.stdout)["candidates"][0]["project"], "p-a")
            mark = self.run_script(*args, "--mark", "p-a")
            self.assertEqual(mark.returncode, 0, mark.stderr)
            saved = json.loads((Path(tmp) / "retros.json").read_text())["projects"]["p-a"]
            self.assertEqual(saved["date"], TODAY.isoformat())
            self.assertEqual(saved["sessions_total"], 30)
            again = json.loads(self.run_script(*args).stdout)
            self.assertEqual(again["candidates"], [])
            self.assertEqual(again["cooling"][0]["project"], "p-a")

    def test_mark_refuses_a_project_that_isnt_the_pick(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / "run.json"
            run.write_text(json.dumps({"cube": cube("p-a", steady(1, 1, 30))}))
            out = self.run_script("--collector", str(run), "--state-dir", tmp, "--today", TODAY.isoformat(), "--mark", "p-z")
            self.assertNotEqual(out.returncode, 0)
            self.assertFalse((Path(tmp) / "retros.json").exists())

    def test_a_run_without_a_cube_says_so(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / "run.json"
            run.write_text(json.dumps({"tools": {}}))
            out = self.run_script("--collector", str(run), "--today", TODAY.isoformat())
            self.assertNotEqual(out.returncode, 0)
            self.assertIn("--trend", out.stderr)


if __name__ == "__main__":
    unittest.main()
