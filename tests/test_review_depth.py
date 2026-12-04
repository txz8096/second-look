"""Synthetic transcripts and report candidates for the review depth gate."""
import datetime as dt
import hashlib
from itertools import combinations
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

from test_report_data import SAMPLE_CANDIDATES, SCRIPTS, check, collect


INTERVIEW = [
    "Help me prepare examples for Thursday's design interview panel.",
    "Mock interview me on product sense questions and critique my responses.",
    "Rehearse how I would explain tradeoffs to prospective hiring managers.",
    "Draft practice answers about resolving conflict during a whiteboard exercise.",
    "Simulate a recruiter screening conversation using my portfolio background.",
]
DECK = [
    "Apply the revised footer to every copy of this slide deck.",
    "Propagate the new attribution across all duplicated presentation files.",
    "Update each exported slideshow with the corrected source credit.",
    "Mirror that provenance line throughout the cloned speaker materials.",
]
UNRELATED = [
    "Compare insulation options for a drafty basement laundry room.",
    "Explain why sourdough starters smell like acetone after feeding.",
    "Plan a weekend cycling route avoiding crowded mountain roads.",
    "Calculate how many seedlings fit inside raised vegetable beds.",
    "Summarize the causes of coastal erosion near barrier islands.",
    "Find sheet music for beginner cello players learning scales.",
    "Organize a pantry inventory by expiration month and storage requirements.",
    "Translate these handwritten instructions from Spanish into English.",
    "Estimate the electricity used by a small aquarium heater.",
    "Identify which migrating birds visit this wetland in spring.",
]


class OpenerSampleTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)

    def write_session(self, source, sid, opener, project, age=1, unattended=False):
        cwd = self.home
        if project:
            cwd = self.home / project
            cwd.mkdir(exist_ok=True)
        timestamp = (self.now - dt.timedelta(hours=age)).isoformat()
        if source == "claude_code":
            path = self.home / ".claude/projects/synthetic" / f"{sid}.jsonl"
            event = {"type": "user", "cwd": str(cwd), "timestamp": timestamp,
                     "message": {"role": "user", "content": opener}}
            if unattended:
                event["entrypoint"] = "sdk-cli"
        else:
            path = self.home / ".codex/sessions/synthetic" / f"{sid}.jsonl"
            event = {"type": "event_msg", "timestamp": timestamp,
                     "payload": {"type": "user_message", "message": opener, "cwd": str(cwd)}}
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(event) + "\n")
        return f"{source}:{hashlib.sha1(sid.encode()).hexdigest()[:8]}"

    def automation(self, days=14):
        run = subprocess.run(
            [sys.executable, str(SCRIPTS / "collect.py"), "--home", str(self.home), "--days", str(days)],
            capture_output=True, text=True, check=True,
        )
        data = json.loads(run.stdout)
        automation = data["automation"]
        automation["opener_sample"] = {
            data["projects"].get(project, project): rows
            for project, rows in automation["opener_sample"].items()
        }
        return automation

    def test_zero_word_matches_still_surface_all_nine_pattern_sessions(self):
        openers = INTERVIEW + DECK + UNRELATED
        for left, right in combinations(map(collect.request_words, openers), 2):
            self.assertFalse(collect.similar(left, right))
        expected = {}
        for project, group in [("Hiring", INTERVIEW), ("Slides", DECK), ("Misc", UNRELATED)]:
            expected[project] = {}
            for i, opener in enumerate(group):
                source = ("claude_code", "codex")[i % 2]
                sid = f"{project}-{i}"
                evidence = self.write_session(source, sid, opener, project)
                expected[project][evidence] = opener

        automation = self.automation()
        self.assertEqual(automation["repeats"], [])
        self.assertEqual(automation["opener_sample_total"], 19)
        self.assertEqual({
            project: {row["id"]: row["opener"] for row in rows}
            for project, rows in automation["opener_sample"].items()
        }, expected)

    def test_cap_balances_projects_and_spreads_picks_over_the_year(self):
        expected = {}
        for project, count, spacing in [("Atlas", 60, 6 * 24), ("Beacon", 22, 1), (None, 1, 1)]:
            expected[project or "Unknown"] = [
                self.write_session("codex", f"{project}-{i}", UNRELATED[0], project, age=i * spacing + 1)
                for i in range(count)
            ]
        self.write_session("codex", "old", UNRELATED[1], "Atlas", age=24 * 366)
        self.write_session("claude_code", "headless", UNRELATED[2], "Atlas", unattended=True)
        self.write_session("codex", "short", "Continue please", "Atlas")

        automation = self.automation(days=365)
        self.assertEqual(automation["opener_sample_total"], 83)
        sample = automation["opener_sample"]
        self.assertEqual(set(sample), set(expected))
        self.assertEqual(sum(map(len, sample.values())), 40)
        self.assertEqual(sorted(map(len, sample.values())), [1, 19, 20])
        for project, rows in sample.items():
            with self.subTest(project=project):
                dates = [row["date"] for row in rows]
                self.assertEqual(dates, sorted(dates, reverse=True))
                self.assertEqual(len({row["id"] for row in rows}), len(rows))
                self.assertEqual(rows[0]["id"], expected[project][0])
                if len(rows) >= 2:
                    self.assertEqual(rows[-1]["id"], expected[project][-1])

        atlas_dates = [dt.date.fromisoformat(row["date"]) for row in sample["Atlas"]]
        self.assertGreaterEqual(len({date.strftime("%Y-%m") for date in atlas_dates}), 10)

    def test_openers_strip_app_context_and_redact_secrets(self):
        opening = ("<app-context>Private context supplied by the app.</app-context>"
                   "Review hiking trail suggestions from guide@example.com before choosing one.")
        evidence = self.write_session("claude_code", "privacy", opening, "Atlas")
        sample = self.automation()["opener_sample"]["Atlas"]
        self.assertEqual(sample, [{
            "id": evidence,
            "date": (self.now - dt.timedelta(hours=1)).astimezone().date().isoformat(),
            "opener": "Review hiking trail suggestions from [redacted] before choosing one.",
        }])


class CorrectionSampleTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)

    def write_session(self, sid, messages, project, unattended=False):
        cwd = self.home / project
        cwd.mkdir(exist_ok=True)
        path = self.home / ".claude/projects/synthetic" / f"{sid}.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        lines = []
        for i, text in enumerate(messages):
            event = {"type": "user", "cwd": str(cwd), "timestamp": (self.now - dt.timedelta(minutes=60 - i)).isoformat(),
                     "message": {"role": "user", "content": text}}
            if unattended:
                event["entrypoint"] = "sdk-cli"
            lines.append(json.dumps(event))
        path.write_text("\n".join(lines) + "\n")
        return f"claude_code:{hashlib.sha1(sid.encode()).hexdigest()[:8]}"

    def corrections(self):
        run = subprocess.run([sys.executable, str(SCRIPTS / "collect.py"), "--home", str(self.home), "--days", "14"],
                             capture_output=True, text=True, check=True)
        data = json.loads(run.stdout)
        return {data["projects"].get(p["project"], p["project"]): p for p in data["corrections"]["by_project"]}

    def test_pushback_comes_first_and_openers_and_headless_runs_stay_out(self):
        deck = self.write_session("deck", [
            "Rewrite slide 4 about my philosophy.",
            "Make the title bigger.",
            "This is too polished, keep my own words: Lead without the title.",
            "When I say links I mean the contents menu, not the external links.",
        ], "Deck")
        self.write_session("nightly", ["Run the nightly review.", "No, use the other folder."], "Deck", unattended=True)
        deck_rows = self.corrections()["Deck"]
        self.assertEqual((deck_rows["followups"], deck_rows["flagged"], deck_rows["flagged_sessions"]), (3, 2, 1))
        self.assertEqual([(r["id"], r["flagged"]) for r in deck_rows["samples"]], [(deck, True), (deck, True), (deck, False)])
        texts = [r["text"] for r in deck_rows["samples"]]
        self.assertNotIn("Rewrite slide 4 about my philosophy.", texts)
        self.assertEqual(texts[-1], "Make the title bigger.")

    def test_sample_is_capped_and_spread_across_projects(self):
        for project, sessions in [("Atlas", 30), ("Beacon", 3)]:
            for i in range(sessions):
                self.write_session(f"{project}-{i}", ["Start the page.", "No, that's not what I meant.", "Shorter."], project)
        rows = self.corrections()
        self.assertEqual(sum(len(p["samples"]) for p in rows.values()), 48)
        self.assertEqual(len(rows["Beacon"]["samples"]), 6)
        self.assertTrue(all(r["flagged"] for r in rows["Atlas"]["samples"][:30]))

    def test_pushback_redacts_secrets(self):
        self.write_session("secret", ["Draft the email.", "No, send it from guide@example.com instead."], "Mail")
        self.assertEqual(self.corrections()["Mail"]["samples"][0]["text"], "No, send it from [redacted] instead.")


class CandidateGateTests(unittest.TestCase):
    def setUp(self):
        self.record = json.loads(SAMPLE_CANDIDATES.read_text())
        self.template = Path(check.DEFAULT_TEMPLATE)
        self.html = self.template.read_text()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.path = self.folder / "candidates.json"

    def problems(self):
        self.path.write_text(json.dumps(self.record))
        return check.candidate_problems(self.html, self.path)

    def test_candidate_file_is_required(self):
        self.assertEqual(check.candidate_problems(self.html, None), [
            "candidates.json is required: record what this review considered (see SKILL.md)"
        ])

    def test_candidate_file_must_be_readable_json(self):
        self.assertIn("candidates.json is missing or unreadable",
                      check.candidate_problems(self.html, self.path))
        self.path.write_text("{")
        self.assertIn("candidates.json is not valid JSON",
                      check.candidate_problems(self.html, self.path))

    def test_required_top_level_fields(self):
        for field in ("review", "areas", "candidates", "openers_reviewed"):
            with self.subTest(field=field):
                value = self.record.pop(field)
                self.assertIn(f"candidates.json is missing {field}", self.problems())
                self.record[field] = value

    def test_each_area_needs_a_verdict(self):
        for area in tuple(self.record["areas"]):
            with self.subTest(area=area):
                value = self.record["areas"].pop(area)
                self.assertIn(f"candidates.json is missing area {area}", self.problems())
                self.record["areas"][area] = value
        self.record["areas"]["context"] = {"status": "skipped", "note": " "}
        self.assertIn("area context has an invalid status", self.problems())
        self.assertIn("area context needs a note", self.problems())

    def test_candidate_fields_are_required(self):
        candidate = self.record["candidates"][0]
        for field in tuple(candidate):
            with self.subTest(field=field):
                value = candidate.pop(field)
                self.assertIn(f"candidate 1 is missing {field}", self.problems())
                candidate[field] = value
        candidate.update(area="unknown", decision="maybe", reason="")
        self.assertIn("candidate 1 has an unknown area", self.problems())
        self.assertIn("candidate 1 has an invalid decision", self.problems())
        self.assertIn("candidate 1 needs a reason", self.problems())

    def test_card_links_are_checked_in_both_directions(self):
        self.record["candidates"][0]["card"] = "overview"
        problems = self.problems()
        self.assertIn("kept candidate 1 must point to a report pattern card", problems)
        self.assertIn("pattern card p-rules has no kept candidate", problems)

    def test_evidence_minimum_and_metric_exception(self):
        candidate = self.record["candidates"][0]
        for evidence in ([], ["codex:00000001"]):
            with self.subTest(evidence=evidence):
                candidate["evidence"] = evidence
                self.assertIn("kept candidate 1 needs at least two evidence IDs or one metric block",
                              self.problems())
        candidate["evidence"] = ["agent_checks.unchecked_ships"]
        self.assertEqual(self.problems(), [])

    def test_kept_card_fails_when_most_sessions_already_do_it(self):
        candidate = self.record["candidates"][2]
        candidate["already_done"] = [82, 93]
        self.assertIn("kept candidate 3: 82 of 93 sessions already do this, "
                      "so its evidence argues against a card. Drop it", self.problems())
        for rate in ([28, 93], [1, 2], None):
            with self.subTest(rate=rate):
                candidate["already_done"] = rate
                self.assertEqual(self.problems(), [])
        for rate in ([93, 82], [0, 0], [1.5, 3], "82/93", [82]):
            with self.subTest(rate=rate):
                candidate["already_done"] = rate
                self.assertIn("kept candidate 3 needs already_done as [sessions that already do it, "
                              "sessions where it applies], or null", self.problems())
        candidate.update(decision="dropped", already_done=[82, 93])
        self.assertNotIn("Drop it", " ".join(self.problems()))

    def test_more_to_act_on_is_only_for_one_or_two_cards(self):
        shown = self.html.replace('briefs-more" aria-labelledby="briefs-more-h" hidden>',
                                  'briefs-more" aria-labelledby="briefs-more-h">')
        self.assertNotEqual(shown, self.html)
        self.assertEqual(self.problems(), [])
        self.html = shown
        self.assertIn("More to act on in this report is for a page with one or two cards: hide it",
                      self.problems())

    def test_checked_repeat_work_requires_openers(self):
        self.record["openers_reviewed"] = 0
        self.assertIn("repeat_work is checked but openers_reviewed is 0", self.problems())
        self.record["areas"]["repeat_work"] = {"status": "not_available", "note": "No eligible openers."}
        self.assertEqual(self.problems(), [])

    def test_skills_record_is_required_when_the_page_shows_results(self):
        del self.record["skills"]
        self.assertTrue(any(p.startswith("candidates.json is missing skills") for p in self.problems()))
        self.html = self.html.replace('id="part-3" data-skills-state="available"', 'id="part-3" data-skills-state="none"')
        self.assertEqual(self.problems(), [])

    def test_skill_counts_agree_across_page_record_and_log(self):
        self.html += "<p>Skills: 2 stale · 3 review · 2 current</p>"
        self.assertTrue(any(p.startswith('the log says "Skills: 2 stale · 3 review · 2 current" but the record gives 5 stale · 4 review · 15 current')
                            for p in self.problems()))
        self.html = self.html.replace("Skills: 2 stale · 3 review · 2 current", "Skills: 5 stale · 4 review · 15 current")
        self.assertEqual(self.problems(), [])
        self.record["skills"]["fix"].remove("api-docs")
        problems = self.problems()
        self.assertTrue(any(p.startswith("Skills to fix has 5 rows for the 4 skills") for p in problems))
        self.assertTrue(any(p.startswith("the Skills summary doesn't give the 4 skills") for p in problems))
        self.assertIn("the Overview's Skills line doesn't give the 4 skills that need a fix", problems)
        self.record["skills"]["look"].append("pr-review")
        self.assertTrue(any(p.startswith("skills lists pr-review more than once") for p in self.problems()))

    def test_a_skill_a_card_fixes_has_no_second_prompt(self):
        self.record["skills"]["fixed_by_card"] = {"pr-review": "p-trust"}
        self.assertTrue(any(p.startswith("pr-review: recommendation card p-trust holds its fix") for p in self.problems()))
        row = re.search(r'<tr><td><b>pr-review</b>.*?</tr>', self.html, re.S).group(0)
        self.html = self.html.replace(row, '<tr><td><b>pr-review</b> names a tool that doesn’t exist</td>'
                                           '<td><a href="#p-trust">Recommendation 3 fixes this.</a></td></tr>')
        self.assertEqual(self.problems(), [])
        self.record["skills"]["fixed_by_card"] = {"pr-review": "p-rules"}
        self.assertIn("p-rules: the prompt doesn't name pr-review, which skills.fixed_by_card says it fixes", self.problems())

    def test_claude_ai_findings_count_only_opened_sessions(self):
        self.record["review"]["app"] = "claude.ai"
        self.assertTrue(any(p.startswith("review.sessions is required on claude.ai") for p in self.problems()))
        self.record["review"]["sessions"] = {"listed": 203, "opened": 70}
        self.assertEqual(self.problems(), [])
        self.html = self.html.replace("alone came up in 9 sessions", "alone came up in about 90 sessions")
        self.html += "<p>About 200 sessions read from summaries. Sessions: 203 listed from summaries · 80 opened in full</p>"
        problems = self.problems()
        self.assertTrue(any(p.startswith("p-rules: counts 90 sessions, but this review opened 70 in full and listed 203") for p in problems))
        self.assertTrue(any(p.startswith('"read from summaries" blurs what was read') for p in problems))
        self.assertTrue(any(p.startswith('the log says "Sessions: 203 listed from summaries · 80 opened in full"') for p in problems))
        self.record["review"]["sessions"] = {"listed": 203, "opened": 3}
        self.assertIn("kept candidates cite 5 sessions but only 3 were opened; a finding rests on sessions opened in full", self.problems())

    def test_one_card_with_dropped_candidates_passes(self):
        for candidate in self.record["candidates"][1:]:
            card = candidate.pop("card")
            candidate.update(decision="dropped", reason="Evidence was thin.")
            self.html = re.sub(rf'<article id="{card}" class="icard">.*?</article>',
                               "", self.html, flags=re.S)
        self.html = re.sub(r"const LIMIT_RECS = .*?;", "const LIMIT_RECS = {};", self.html)
        self.path.write_text(json.dumps(self.record))
        report = self.folder / "report.html"
        report.write_text(self.html)
        result = subprocess.run(
            [sys.executable, str(SCRIPTS / "check_report.py"), str(report),
             "--template", str(report), "--candidates", str(self.path)],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.strip(), "Design check passed.")
