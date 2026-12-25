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


class CardAppsCheckTests(unittest.TestCase):
    """check_report.py holds the retro card to the apps retro.py gives, worked out again from the all-history run."""
    BOTH = cube("/p/both", steady(1, 1, 12), "codex") + cube("/p/both", steady(1, 2, 20), "claude_code")
    WITH_OTHER = BOTH + cube("/p/other", steady(1, 1, 20, start=3), "cursor")

    def problems(self, tags, rows=None, generated=TODAY.isoformat() + "T10:00", only=None, card="p-retro", state=None):
        import check_report
        html = f'<article id="{card}" class="icard"><h3>Look back</h3><p class="ic-tags"><span class="chip">Likely</span> {tags}</p></article>'
        with tempfile.TemporaryDirectory() as tmp:
            reports = Path(tmp) / "reports"
            reports.mkdir()
            path = reports / "run.history.json"
            path.write_text(json.dumps({"generated": generated, "cube": self.BOTH if rows is None else rows}))
            window = reports / "run.evidence.json"
            window.write_text(json.dumps({"generated": generated}))
            if state is not None:
                (Path(tmp) / "retros.json").write_text(json.dumps({"projects": state}))
            return check_report.retro_app_problems(html, {"review": {"only": only}, "candidates": []}, [str(window), str(path)])

    def test_the_first_projects_apps_pass_in_any_order(self):
        self.assertEqual(self.problems("Claude Code, Codex"), [])
        self.assertEqual(self.problems("Codex, Claude Code"), [])

    def test_one_app_of_two_fails_and_says_which_to_name(self):
        self.assertEqual(self.problems("Claude Code"), [
            "p-retro names Claude Code, but the project retro.py lists first has sessions in Claude Code, Codex. "
            "Name exactly the apps in card_apps from retro.py's output, spelled as it prints them"])
        self.assertEqual(len(self.problems("Claude Code, Codex, Grok Build")), 1)

    def test_an_app_id_in_place_of_its_name_fails(self):
        self.assertEqual(len(self.problems("claude_code, codex")), 1)

    def test_another_projects_apps_dont_pass(self):
        # /p/both is listed first; a card naming only the other project's app is the bug this check is for
        self.assertEqual(len(self.problems("Grok Build", self.WITH_OTHER)), 1)
        self.assertEqual(self.problems("Claude Code, Codex", self.WITH_OTHER), [])

    def test_a_project_cooling_down_gives_way_to_the_next(self):
        cooling = {"/p/both": {"date": (TODAY - dt.timedelta(days=5)).isoformat(), "sessions_total": 20}}
        self.assertEqual(self.problems("Grok Build", self.WITH_OTHER, state=cooling), [])
        self.assertEqual(len(self.problems("Claude Code, Codex", self.WITH_OTHER, state=cooling)), 1)

    def test_this_reviews_own_mark_changes_nothing(self):
        # the check runs again after --mark recorded the first project on the review's day
        marked = {"/p/both": {"date": TODAY.isoformat(), "sessions_total": 22}}
        self.assertEqual(self.problems("Claude Code, Codex", self.WITH_OTHER, state=marked), [])
        self.assertEqual(len(self.problems("Grok Build", self.WITH_OTHER, state=marked)), 1)

    def test_a_later_reviews_mark_leaves_any_passing_project(self):
        # an old report checked after a later review marked a project: the state it saw is gone
        later = {"/p/both": {"date": (TODAY + dt.timedelta(days=9)).isoformat(), "sessions_total": 30}}
        self.assertEqual(self.problems("Grok Build", self.WITH_OTHER, state=later), [])
        self.assertEqual(self.problems("Claude Code, Codex", self.WITH_OTHER, state=later), [])
        self.assertEqual(len(self.problems("Codex", self.WITH_OTHER, state=later)), 1)

    def test_left_alone_without_a_card_a_project_or_the_whole_history(self):
        self.assertEqual(self.problems("Claude Code", card="p-other"), [])
        self.assertEqual(self.problems("Claude Code", rows=cube("/p/a", steady(1, 1, 5))), [])
        self.assertEqual(self.problems("Claude Code", only="one project"), [])
        self.assertEqual(self.problems("Claude Code", generated=None), [])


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

    def test_card_apps_are_the_first_candidates_apps(self):
        # the card names where the first project's sessions ran, as the report writes them, and nothing from the others
        rows = (cube("/p/both", steady(1, 1, 12), "codex") + cube("/p/both", steady(1, 2, 20), "claude_code")
                + cube("/p/other", steady(1, 1, 20, start=3), "cursor"))
        out = self.pick(rows)
        self.assertEqual(out["candidates"][0]["project"], "/p/both")
        self.assertEqual(out["card_apps"], ["Claude Code", "Codex"])
        self.assertIsNone(self.pick(cube("/p/a", steady(1, 1, 5)))["card_apps"])

    def test_days_count_back_from_the_collector_runs_day(self):
        # run a day later, the script gives the same answer: a session 89 days back still counts
        rows = cube("/p/a", steady(1, 2, 30), "claude_code") + cube("/p/a", [(89, 1, 0, 0)], "codex")
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / "run.json"
            run.write_text(json.dumps({"generated": TODAY.isoformat() + "T23:50", "cube": rows}))
            out = json.loads(subprocess.run([sys.executable, str(SCRIPTS / "retro.py"), "--collector", str(run)],
                                            capture_output=True, text=True, check=True).stdout)
        self.assertEqual(out["card_apps"], ["Claude Code", "Codex"])
        self.assertEqual(retro.pick(rows, {}, TODAY + dt.timedelta(days=1))["card_apps"], ["Claude Code"])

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
