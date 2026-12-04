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

from test_report_data import SAMPLE_CANDIDATES, SAMPLE_COLLECTOR, SCRIPTS, check, collect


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
        candidate["evidence"] = ["usage.long_sessions"]
        self.assertEqual(self.problems(), [])

    def test_kept_card_fails_when_most_sessions_already_do_it(self):
        candidate = self.record["candidates"][2]
        candidate["already_done"] = [82, 93]
        self.assertIn("kept candidate 3: 82 of 93 sessions already do this, "
                      "so its evidence argues against a card. Drop it", self.problems())
        for rate in ([28, 93], [1, 2]):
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
        self.html = self.html.replace('briefs-more" aria-labelledby="briefs-more-h" hidden>',
                                      'briefs-more" aria-labelledby="briefs-more-h">')
        self.path.write_text(json.dumps(self.record))
        report = self.folder / "report.html"
        report.write_text(self.html)
        result = subprocess.run(
            [sys.executable, str(SCRIPTS / "check_report.py"), str(report),
             "--template", str(report), "--candidates", str(self.path)],
            capture_output=True, text=True,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        notice, verdict = result.stdout.strip().splitlines()
        self.assertTrue(notice.startswith("Skipped: evidence IDs, evidence dates and strong signals weren't checked"))
        self.assertEqual(verdict, "Design check passed.")

    def one_card(self):
        """The sample cut down to its first card, with the other candidates dropped."""
        for candidate in self.record["candidates"][1:]:
            card = candidate.pop("card")
            candidate.update(decision="dropped", reason="Evidence was thin.")
            self.html = re.sub(rf'<article id="{card}" class="icard">.*?</article>', "", self.html, flags=re.S)

    def test_review_needs_its_date_and_window(self):
        for review in ({"app": "Codex"}, {"app": "Codex", "date": "2026-11-29", "window": ["2026-11-29", "2026-11-16"]},
                       {"app": "Codex", "date": "Nov 29", "window": ["2026-11-16", "2026-11-29"]}):
            with self.subTest(review=review):
                self.record["review"] = review
                self.assertTrue(any(p.startswith('review needs date ("YYYY-MM-DD") and window') for p in self.problems()))

    def test_a_rate_block_needs_its_rate(self):
        candidate = self.record["candidates"][2]
        for evidence in (["agent_checks"], ["agent_checks.unchecked_ships", "claude_code:00000001"], ["last_4_weeks.briefed"]):
            with self.subTest(evidence=evidence):
                candidate.update(evidence=evidence, already_done=None)
                self.assertTrue(any(p.startswith(f"kept candidate 3 rests on {evidence[0].split('.unchecked')[0]}, which has its own rate")
                                    for p in self.problems()))
        candidate["already_done"] = [84, 97]
        self.assertIn("kept candidate 3: 84 of 97 sessions already do this, so its evidence argues against a card. Drop it",
                      self.problems())
        candidate.update(decision="dropped", already_done=None)
        candidate.pop("card")
        self.assertNotIn("has its own rate", " ".join(self.problems()))

    def test_a_date_is_no_evidence_id(self):
        self.record["candidates"][1]["evidence"] = ["claude_code:2026-11-17", "codex:00000002"]
        self.assertTrue(any(p.startswith("candidate 2 cites claude_code:2026-11-17, which is a date where the session's ID goes")
                            for p in self.problems()))

    def test_skills_record_says_which_checks_ran(self):
        del self.record["skills"]["checks"]
        self.assertTrue(any(p.startswith("skills.checks is required when skills were checked") for p in self.problems()))
        self.record["skills"]["checks"] = ["opened"]
        self.assertTrue(any(p.startswith("skills.checks is required when skills were checked") for p in self.problems()))
        self.record["skills"]["checks"] = ["inventory"]
        self.assertTrue(any(p.startswith("15 skills count as up to date, but skills.checks lists only the inventory")
                            for p in self.problems()))
        self.record["skills"]["checks"] = ["inventory", "fact_check"]
        self.assertEqual(self.problems(), [])

    def test_skills_page_with_no_rows_says_what_is_up_to_date(self):
        empty = '<div class="part page" id="part-3" data-skills-state="available"><div class="part-head">' \
                '<h2>Keep your skills current</h2><p class="headline">HEADLINE</p></div></div>\n'
        self.html = re.sub(r'<div class="part page" id="part-3".*?(?=<div class="part page" id="part-1")', lambda _: empty, self.html, flags=re.S)
        self.html = re.sub(r'(<a class="dest" href="#part-3">.*?<span class="dest-d">).*?(</span>)', r"\1All 24 skills are up to date.\2", self.html, flags=re.S)
        self.record["skills"].update(fix=[], look=[], unverified=[])
        bare = self.html.replace("HEADLINE", "24 skill files opened and contained instructions.")
        said = self.html.replace("HEADLINE", "All 24 skills you use are up to date.")
        self.html = bare
        self.assertTrue(any(p.startswith("the Skills page has no rows and its summary doesn't say the 24 skills checked are up to date")
                            for p in self.problems()))
        self.html = said
        self.assertEqual(self.problems(), [])
        self.record["skills"]["unverified"] = ["pdf-tools"]
        problems = self.problems()
        self.assertTrue(any(p.startswith("skills.unverified names 1 skills, but the Skills page has no scan line") for p in problems))
        self.assertTrue(any(p.startswith("the Skills page has no rows and its summary doesn't say the 23 skills") for p in problems))

    def test_one_card_points_to_the_rest_of_the_report(self):
        self.one_card()
        problems = self.problems()
        self.assertTrue(any(p.startswith('the page has 1 recommendation and skills.fix names skills that need a fix, so show "More to act on in this report"')
                            and 'href="#fix-first"' in p for p in problems))
        self.assertTrue(any("Report sources lists an app or export that isn't included" in p and 'href="#scope-details"' in p for p in problems))
        self.html = self.html.replace('briefs-more" aria-labelledby="briefs-more-h" hidden>', 'briefs-more" aria-labelledby="briefs-more-h">')
        self.assertEqual(self.problems(), [])
        self.html = re.sub(r'<a class="dest" href="#scope-details">.*?</a>', "", self.html, count=1, flags=re.S)
        self.assertEqual(len(self.problems()), 1)
        self.html = self.html.replace('{"id": "gemini_web", "state": "missing"}', '{"id": "gemini_web", "state": "export"}')
        self.assertEqual(self.problems(), [])

    def test_coverage_line_keeps_its_form_and_dates(self):
        line = re.search(r'<p class="def report-span">.*?</p>', self.html).group(0)
        self.html = self.html.replace(line, '<p class="def report-span">First review through November 29, 2026. Charts end with the last complete week.</p>')
        self.assertTrue(any(p.startswith('the coverage line reads "First review through November 29, 2026.') for p in self.problems()))
        self.html = self.html.replace('<p class="def report-span">First review', '<p class="def">First review')
        self.assertTrue(any(p.startswith("the Overview has no coverage line (p.report-span)") for p in self.problems()))
        self.html = self.html.replace('id="overview" data-history="full"', 'id="overview" data-history="sparse"')
        self.assertEqual(self.problems(), [])

    def test_coverage_line_matches_the_window_and_the_end_week(self):
        self.html = self.html.replace("This review reads your sessions from Nov 16 to Nov 29", "This review reads your sessions from Nov 2 to Nov 29")
        self.assertIn("the coverage line's dates don't match review.window (2026-11-16 to 2026-11-29); "
                      "it reads from the window's first day to the review day", self.problems())
        self.record["review"]["window"][0] = "2026-11-02"
        self.assertEqual(self.problems(), [])
        self.html = self.html.replace("Charts and 4-week numbers run through Nov 29", "Charts and 4-week numbers run through Nov 22")
        self.assertIn("the coverage line says charts run through Nov 22, but the END week closes on Nov 29; take the Sunday from END",
                      self.problems())

    def test_claude_ai_sample_coverage_line_is_accepted(self):
        line = re.search(r'<p class="def report-span">.*?</p>', self.html).group(0)
        self.html = self.html.replace(line, '<p class="def report-span">This review reads a sample of your claude.ai sessions '
                                            'from Nov 3 to Nov 27, and skills were checked on Nov 29.</p>')
        self.assertEqual(self.problems(), [])


class CollectedDataTests(unittest.TestCase):
    """The record against the collector's output (check_report.py --data)."""

    def setUp(self):
        self.record = json.loads(SAMPLE_CANDIDATES.read_text())
        self.data = json.loads(SAMPLE_COLLECTOR.read_text())

    def problems(self):
        return check.data_problems(self.record, self.data)

    def test_sample_record_matches_the_sample_collector_output(self):
        self.assertEqual(self.problems(), [])

    def test_evidence_ids_exist_in_the_collected_sessions(self):
        self.record["candidates"][1]["evidence"] = ["claude_code:0000beef", "codex:00000002"]
        self.assertEqual(self.problems(), ["candidate 2 cites claude_code:0000beef, which isn't a session in the collector's output; "
                                           "cite the id beside a sample you opened"])
        self.record["candidates"][1]["evidence"] = ["claude_ai:6b1f-past-chat", "codex:00000002", "figma:figma-use"]
        self.assertEqual(self.problems(), [])

    def test_dated_evidence_stays_inside_the_review_window(self):
        self.record["candidates"][5]["evidence"][0] = "claude_code:00000007"
        self.assertEqual(self.problems(), ["candidate 6 cites claude_code:00000007, dated 2026-10-30, outside the review window "
                                           "(2026-11-16 to 2026-11-29); dated evidence stays inside the window"])
        self.record["candidates"][5].update(decision="dropped", reason="Too old.")
        self.assertEqual(len(self.problems()), 1)

    def test_each_strong_signal_needs_a_candidate(self):
        cases = [
            ("corrections", lambda d: d["corrections"]["by_project"][0].update(flagged=6, flagged_sessions=4),
             "6 flagged corrections in 1 project with 3 or more across at least 2 sessions (corrections.by_project)", ["corrections.by_project"]),
            ("delegation", lambda d: d["delegation"].update(read_heavy_usage_share=0.38),
             "sessions crowded with lookups took 38% of usage (delegation.read_heavy_usage_share)", ["delegation.read_heavy_samples"]),
            (None, lambda d: d["limits"]["apps"][0].update(since_review=4, weekly={"hits": [], "since_review": 2}),
             "Claude Code filled its 5-hour limit 4 times and its weekly limit 2 times in the period this review covers (limits)", ["limits"]),
        ]
        for area, change, what, evidence in cases:
            with self.subTest(signal=what):
                self.setUp()
                change(self.data)
                self.assertTrue(any(p.startswith(f"no candidate considers a strong signal: {what}. Record one ") for p in self.problems()),
                                self.problems())
                self.record["candidates"].append({"id": "c7", "area": area or "usage", "pattern": "Considered.", "evidence": evidence,
                                                  "decision": "dropped", "reason": "Read the samples; nothing recurring."})
                self.assertEqual(self.problems(), [])

    def test_signals_the_sample_covers_fail_once_their_candidate_is_gone(self):
        del self.record["candidates"][3:5]   # long sessions, model choice
        del self.record["candidates"][1]     # briefing
        signals = [p.split(": ", 1)[1].split(" (")[0] for p in self.problems()]
        self.assertEqual(signals, ["very long sessions took 62% of usage", "40% of 40 new-work sessions started with a brief in the last 4 weeks",
                                   "light sessions on one model took 11% of usage"])

    def test_quiet_numbers_ask_for_nothing(self):
        self.record["candidates"] = []
        self.data["usage"].update(long_share=0.49)
        self.data["usage"]["models"][0]["light_share"] = 0.04
        self.data["last_4_weeks"]["briefed"].update(now=0.2, sessions_now=9)
        self.assertEqual(self.problems(), [])
        self.assertEqual(check.data_problems(self.record, {}), [])

    def run_checker(self, *extra):
        return subprocess.run([sys.executable, str(SCRIPTS / "check_report.py"), check.DEFAULT_TEMPLATE,
                               "--candidates", str(SAMPLE_CANDIDATES), *extra], capture_output=True, text=True)

    def test_checker_reads_the_collector_output_when_given(self):
        result = self.run_checker("--data", str(SAMPLE_COLLECTOR))
        self.assertEqual((result.returncode, result.stdout.strip()), (0, "Design check passed."), result.stdout + result.stderr)
        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder) / "collector.json"
            self.data["usage"]["long_share"] = 0.81
            self.data["agent_checks"]["unchecked_samples"] = []
            self.record["candidates"][3]["evidence"] = ["usage.models"]
            record = Path(folder) / "candidates.json"
            record.write_text(json.dumps(self.record))
            data.write_text(json.dumps(self.data))
            result = subprocess.run([sys.executable, str(SCRIPTS / "check_report.py"), check.DEFAULT_TEMPLATE,
                                     "--candidates", str(record), "--data", str(data)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            self.assertIn("candidate 2 cites claude_code:00000001, which isn't a session in the collector's output", result.stdout)
            self.assertIn("no candidate considers a strong signal: very long sessions took 81% of usage", result.stdout)
            data.write_text("not json")
            result = self.run_checker("--data", str(data))
            self.assertEqual(result.returncode, 1)
            self.assertIn("isn't the JSON that collect.py prints", result.stdout)

    def test_checker_says_when_the_collector_checks_were_skipped(self):
        result = self.run_checker()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stdout.splitlines()[0],
                         "Skipped: evidence IDs, evidence dates and strong signals weren't checked against the collected sessions. "
                         "Pass --data <the output of collect.py> to check them.")


if __name__ == "__main__":
    unittest.main()
