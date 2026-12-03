"""Synthetic data only: one list of situations, run against every reader in collect.py.

Each app's fake history (tests/fake_histories.py) holds the same situations in that app's log format.
Every reader must return the same counts. A reader that can't tell a situation from its app's log
skips it by name, with the reason collect.READER_LIMITS gives.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import fake_histories as fake
from test_report_data import SCRIPTS, SAMPLE_CANDIDATES, check, collect

# reader name -> (writes the fake history, reads it back)
READERS = {
    "claude_code": (fake.claude_code, lambda home, src: collect.claude_code(home, fake.CUTOFF)),
    "codex": (fake.codex, lambda home, src: collect.codex(home, fake.CUTOFF)),
    "cursor": (fake.cursor, lambda home, src: collect.cursor(home, fake.CUTOFF)),
    "antigravity": (fake.antigravity, lambda home, src: collect.antigravity(home, fake.CUTOFF)),
    "claude_ai": (fake.claude_export, lambda home, src: collect.claude_export(src, fake.CUTOFF)),
    "chatgpt": (fake.chatgpt_export, lambda home, src: collect.chatgpt_export(src, fake.CUTOFF)),
    "gemini_web": (fake.gemini_export, lambda home, src: collect.gemini_export(src, fake.CUTOFF)),
}


def counts(agg):
    """What the report counts, from the shared path every reader feeds."""
    rows = collect.sessions_of([agg])
    cube = collect.session_cube(rows)
    total = lambda key: sum(r[key] for r in cube)
    return {"sessions": total("sessions"), "messages": total("prompts"), "briefable": total("briefable"),
            "briefed": total("briefed"), "corrections": total("corrections"), "restarts": total("restarts"),
            "unattended": sum(r["unattended"] for r in rows)}


class EveryReaderTests(unittest.TestCase):
    def read(self, name):
        write, read = READERS[name]
        with tempfile.TemporaryDirectory() as home:
            agg = read(home, write(home))
            self.assertEqual(agg.name, name)
            return agg

    def test_the_list_covers_every_reader_the_collector_has(self):
        self.assertEqual(set(READERS), collect.CODING_TOOLS | {"claude_ai", "chatgpt", "gemini_web"})
        self.assertLessEqual(set(collect.READER_LIMITS), set(READERS))

    def test_every_reader_returns_the_same_counts(self):
        for name in READERS:
            with self.subTest(reader=name):
                limits = collect.READER_LIMITS.get(name, {})
                expected = dict(fake.EXPECTED)
                if "headless" not in limits:
                    for key, extra in fake.WITH_HEADLESS.items():
                        expected[key] += extra
                self.assertEqual(counts(self.read(name)), expected)

    def test_messages_the_app_wrote_are_not_the_users(self):
        for name in READERS:
            with self.subTest(reader=name):
                texts = [text for _, _, text in self.read(name).prompts]
                for written in (fake.INJECTED, fake.NOTICE, fake.HELPER, "An early message"):
                    self.assertFalse([t for t in texts if written[:40] in t], f"{name} counted: {written[:40]}")

    def test_helper_runs_are_named_so_saved_history_drops_them(self):
        expected = {"codex": {"helper", "handed-over"}, "cursor": {"helper", "copy"}}
        for name in READERS:
            limits = collect.READER_LIMITS.get(name, {})
            with self.subTest(reader=name):
                if name == "claude_code":
                    self.skipTest("Claude Code logs a helper's turns inside the user's session, so there is no session to name")
                if "helper" in limits:
                    self.skipTest(limits["helper"])
                self.assertEqual(self.read(name).helper_runs, expected[name])

    def test_headless_runs_are_marked_where_the_log_records_them(self):
        for name in READERS:
            limits = collect.READER_LIMITS.get(name, {})
            with self.subTest(reader=name):
                if "headless" in limits:
                    self.skipTest(limits["headless"])
                self.assertEqual(self.read(name).unattended, {"headless"})

    def test_an_unattended_run_says_nothing_about_habits(self):
        for name in READERS:
            with self.subTest(reader=name):
                rows = [r for r in collect.sessions_of([self.read(name)]) if r["unattended"]]
                self.assertTrue(rows)
                for r in rows:
                    self.assertEqual((r["briefable"], r["briefed"], r["corrections"], r["checked"], r["build"], r["restart"]),
                                     (False, False, 0, False, False, False))


class AppGapTests(unittest.TestCase):
    """check_report.py stops a report where one app's habit rate is far from the other apps'."""
    def row(self, source, sessions, restarts=0, briefed=0, checked=0, corrections=0):
        return {"week": "2026-10-12", "source": source, "category": "coding", "sessions": sessions, "prompts": sessions * 4,
                "briefable": sessions, "briefed": briefed, "build": sessions, "checked": checked,
                "restarts": restarts, "corrections": corrections}

    def test_flags_the_app_that_counted_its_own_reviewer_sessions(self):
        # the real case: Codex at 41% restarts beside Claude Code's 1%
        cube = [self.row("claude_code", 400, restarts=4), self.row("codex", 123, restarts=50)]
        gaps = check.app_gaps(cube)
        self.assertEqual([(g["app"], g["measure"]) for g in gaps], [("codex", "restarts")])
        problem = check.app_gap_problems(cube)[0]
        self.assertIn("Codex restarted sessions: 41% of 123, beside 1% of 400", problem)
        self.assertEqual(check.app_gap_problems(cube, ["codex:restarts"]), [])

    def test_names_only_the_app_furthest_from_the_rest(self):
        cube = [self.row("claude_code", 400, restarts=8), self.row("cursor", 40, restarts=2), self.row("codex", 120, restarts=50)]
        self.assertEqual([(g["app"], g["measure"]) for g in check.app_gaps(cube)], [("codex", "restarts")])

    def test_ordinary_differences_and_small_samples_pass(self):
        alike = [self.row("claude_code", 400, restarts=8, briefed=116, checked=56),
                 self.row("codex", 60, restarts=3, briefed=12, checked=11), self.row("cursor", 30, restarts=2, briefed=3, checked=1)]
        self.assertEqual(check.app_gaps(alike), [])
        few = [self.row("claude_code", 400, restarts=4), self.row("codex", check.APP_GAP_MIN - 1, restarts=20)]
        self.assertEqual(check.app_gaps(few), [])
        self.assertEqual(check.app_gaps([self.row("codex", 123, restarts=50)]), [])

    def test_the_checker_fails_the_report_until_the_gap_is_reviewed(self):
        cube = [self.row("claude_code", 400, restarts=4), self.row("codex", 123, restarts=50)]
        template = Path(check.DEFAULT_TEMPLATE).read_text()
        self.assertIn("const CUBE = sampleCube()", template)
        with tempfile.TemporaryDirectory() as folder:
            report = Path(folder) / "report.html"
            report.write_text(template.replace("const CUBE = sampleCube()", "const CUBE = " + json.dumps(cube)))
            run = lambda *more: subprocess.run([sys.executable, str(SCRIPTS / "check_report.py"), str(report), "--template", str(report),
                                                "--candidates", str(SAMPLE_CANDIDATES), *more], capture_output=True, text=True)
            failed = run()
            self.assertEqual(failed.returncode, 1, failed.stdout + failed.stderr)
            self.assertIn("Codex restarted sessions: 41% of 123", failed.stdout)
            self.assertNotIn("Codex restarted sessions", run("--app-gap-reviewed", "codex:restarts").stdout)


if __name__ == "__main__":
    unittest.main()
