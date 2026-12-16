"""A build that passes its check leaves the review's Log entry, so a review that stops there is still followed up.

Each test runs fill_report.py the way SKILL.md gives it, in a temporary .second-look folder, then reads log.md.
"""
import copy, json, os, re, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "plugins/second-look/skills/second-look/scripts"
FIXTURES = ROOT / "tests/fixtures"
SAMPLE = json.loads((FIXTURES / "sample-report.content.json").read_text())
CANDIDATES = json.loads((FIXTURES / "sample-candidates.json").read_text())
DAY = "2026-11-29"
FULL = """## 2026-11-29 (covers Nov 16 – 29)
Run: Codex · unknown · effort unknown
Snapshot (last 4 weeks): 41 sessions a week · 52% briefed
Report: /wherever/the/draft/says.html
Findings: P1 rules retyped across apps · P2 3 · P3 2
Recommendations: [ ] Save your style rules once · [ ] Check beta work before it ships
Bets: Save your style rules once: track rules retyped; keep if under 1 a week; check 2026-12-13
Retro: listed second-look
"""


def passing_content():
    """The sample content, with the wording the design check asks for."""
    c = copy.deepcopy(SAMPLE)
    c["overview"]["summary"] = {"lead": "Most of your restarts begin on new work.",
                                "body": "Familiar projects start with a brief now. Very long sessions take most of your usage."}
    c["habits"]["notes"] = {"clear": {"lead": "Restarts rose on new work.", "body": "New projects don’t start with a brief yet."}}
    c["habits"]["milestones"] = [{"week": "2026-08-17", "label": "Saved global rules"}]
    c["habits"]["automate"] = [{"ask": "Summarize this week’s commits", "count": "5 times in 4 weeks", "recommendation": {
        "app": "claude-desktop", "line": "Ask Claude Code to summarize your commits every Friday as a scheduled task.",
        "prompt": "Every Friday, summarize this week’s commits. Set that up as a scheduled task.\nShow me the task first, and wait for my yes."}}]
    return c


@unittest.skipUnless(shutil.which("node"), "node isn't installed; tests/sample-history.mjs needs it")
class LogEntry(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shared = Path(tempfile.mkdtemp())
        subprocess.run(["node", str(ROOT / "tests/sample-history.mjs"), str(cls.shared / "history.json")], check=True)
        # the charts' prerender isn't under test: a browser that can't start leaves the report complete
        (cls.shared / "chrome").write_text("#!/bin/sh\nexit 1\n")
        (cls.shared / "chrome").chmod(0o755)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.shared, ignore_errors=True)

    def setUp(self):
        self.home = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        self.state = self.home / ".second-look"
        self.scratch = self.home / "scratch"
        self.scratch.mkdir()
        self.report = self.state / "reports" / f"{DAY}.html"
        self.log = self.state / "log.md"

    def run_script(self, *args):
        return subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True,
                              env={**os.environ, "HOME": str(self.home), "SECOND_LOOK_CHROME": str(self.shared / "chrome")})

    def fill(self, content=None, *extra, candidates=CANDIDATES, out=None):
        (self.scratch / "c.json").write_text(json.dumps(content or passing_content()))
        (self.scratch / "k.json").write_text(json.dumps(candidates))
        return self.run_script(SCRIPTS / "fill_report.py", self.scratch / "c.json", "--candidates", self.scratch / "k.json",
                               "--evidence", FIXTURES / "sample-collector.json", "--evidence", self.shared / "history.json",
                               "--out", out or self.report, *extra)

    def passes(self, r):
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Design check passed.", r.stdout)

    def save(self, text=FULL, report=None):
        (self.scratch / "log.md").write_text(text)
        return self.run_script(SCRIPTS / "log_entry.py", self.scratch / "log.md", "--report", report or self.report)

    def entries(self):
        return re.findall(r"^## .*$", self.log.read_text(), re.M) if self.log.exists() else []

    def boxes(self):
        return re.search(r"^Recommendations: (.*)$", self.log.read_text(), re.M)[1].count("[ ]")

    def test_a_review_that_stops_after_the_build_leaves_its_entry(self):
        r = self.fill()
        self.passes(r)
        self.assertIn("Finish it with log_entry.py", r.stdout)
        log = self.log.read_text()
        self.assertEqual(self.entries(), ["## 2026-11-29 (covers Nov 16 – Nov 29)"])
        self.assertIn("Run: Codex · unknown · effort unknown\n", log)
        self.assertIn(f"Report: {self.report}\n", log)
        cards = SAMPLE["recommendations"]["cards"]
        for card in cards:
            if card["id"] == "p-retro":   # it gets no box: nothing about it is followed up
                self.assertNotIn(card["title"], log)
            else:
                self.assertIn(f"[ ] {card['title']}", log)
                self.assertIn(card["recommendation"]["action"].rstrip("."), log)
        self.assertEqual(self.boxes(), len(cards) - 1)
        self.assertIn("\nUnfinished: ", log)

    def test_building_again_keeps_one_entry(self):
        self.passes(self.fill())
        before = self.log.read_text()
        self.passes(self.fill())
        self.assertEqual(self.log.read_text(), before)
        c = passing_content()
        c["recommendations"]["cards"][0]["title"] = "The same rules get typed again in each app"
        self.passes(self.fill(c))
        self.assertEqual(len(self.entries()), 1)
        self.assertIn("The same rules get typed again in each app", self.log.read_text())
        self.assertNotIn(SAMPLE["recommendations"]["cards"][0]["title"], self.log.read_text())

    def test_a_report_that_fails_adds_none(self):
        c = passing_content()
        c["recommendations"]["cards"][0]["title"] = "Has <b>HTML</b>"
        self.assertEqual(self.fill(c).returncode, 1)          # the content check
        self.assertFalse(self.log.exists())
        bad = copy.deepcopy(CANDIDATES)
        bad["openers_reviewed"] = -1
        r = self.fill(candidates=bad)                         # the design check, after the report is written
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertTrue(self.report.exists())
        self.assertFalse(self.log.exists())

    def test_a_build_without_the_check_adds_none(self):
        self.assertEqual(self.fill(None, "--no-finish").returncode, 0)
        self.assertFalse(self.log.exists())

    def test_a_report_saved_elsewhere_never_reaches_the_home_log(self):
        self.passes(self.fill(out=self.home / "elsewhere" / "r.html"))
        self.assertFalse(self.log.exists())
        self.passes(self.fill(None, "--state-dir", self.state, out=self.home / "elsewhere" / "r.html"))
        self.assertEqual(len(self.entries()), 1)

    def test_earlier_entries_stay_as_they_are(self):
        self.state.mkdir()
        earlier = "# Second Look log\n\n## 2026-11-15 (covers Nov 2 – 15)\nReport: ~/.second-look/reports/2026-11-15.html\nRecommendations: [ ] Brief first"
        self.log.write_text(earlier)   # no newline at the end
        self.passes(self.fill())
        self.assertTrue(self.log.read_text().startswith(earlier + "\n\n## 2026-11-29"))

    def test_the_full_entry_takes_the_place_of_the_builds(self):
        self.passes(self.fill())
        r = self.save()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        log = self.log.read_text()
        self.assertEqual(self.entries(), ["## 2026-11-29 (covers Nov 16 – 29)"])
        self.assertIn(f"Report: {self.report}\n", log)        # the real path, whatever the draft says
        self.assertNotIn("/wherever", log)
        self.assertNotIn("Unfinished: ", log)
        self.assertIn("Bets: Save your style rules once", log)
        self.save()
        self.assertEqual(self.log.read_text(), log)
        r = self.fill()                                       # a later build keeps what the review wrote
        self.passes(r)
        self.assertIn("already has this report's full entry", r.stdout)
        self.assertEqual(self.log.read_text(), log)

    def test_a_card_added_later_joins_the_full_entry(self):
        """Reading the older sessions on the same day rebuilds the same report with more cards."""
        c, k = passing_content(), copy.deepcopy(CANDIDATES)
        dropped = c["recommendations"]["cards"].pop(4)
        self.assertEqual(dropped["id"], "p-retry")
        self.passes(self.fill(c, candidates={**k, "candidates": [x for x in k["candidates"] if x.get("card") != "p-retry"]}))
        self.save()
        self.passes(self.fill())
        log = self.log.read_text()
        self.assertEqual(len(self.entries()), 1)
        self.assertEqual(self.boxes(), 3)
        self.assertIn(f"[ ] {dropped['title']}", log)
        self.assertIn("Bets: Save your style rules once", log)
        self.passes(self.fill())
        self.assertEqual(self.log.read_text(), log)

    def test_an_entry_appended_by_hand_wins_over_the_builds(self):
        self.passes(self.fill())
        with self.log.open("a") as f:
            f.write("\n" + FULL.replace("/wherever/the/draft/says.html", f"~/.second-look/reports/{DAY}.html"))
        self.assertEqual(len(self.entries()), 2)
        self.passes(self.fill())
        self.assertEqual(self.entries(), ["## 2026-11-29 (covers Nov 16 – 29)"])

    def test_a_draft_that_isnt_one_entry_changes_nothing(self):
        self.passes(self.fill())
        before = self.log.read_text()
        for draft in ("", "Recommendations: [ ] Brief first\n", FULL + "\n" + FULL):
            self.assertEqual(self.save(draft).returncode, 1, draft)
            self.assertEqual(self.log.read_text(), before)

    def test_a_log_that_cant_be_written_doesnt_fail_the_report(self):
        self.log.mkdir(parents=True)
        r = self.fill()
        self.passes(r)
        self.assertIn("Couldn't save the Log entry", r.stdout)


if __name__ == "__main__":
    unittest.main()
