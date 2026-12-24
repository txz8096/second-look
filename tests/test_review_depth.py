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

    def test_the_retro_card_and_the_retro_area_go_together(self):
        # A Dec 11 claude:sonnet eval run filed the p-retro candidate under repeat_work, so the
        # eval counted the retro card as a kept pattern that matched nothing planted (MEL-167).
        retro = self.record["candidates"][6]
        self.assertEqual((retro["card"], retro["area"]), ("p-retro", "retro"))
        retro["area"] = "repeat_work"
        self.assertIn("candidate 7 is the project retro card's candidate (p-retro): its area is retro, "
                      "not repeat_work", self.problems())
        retro.update(area="retro", card="p-retry")
        self.assertIn("candidate 7 has area retro, which only the project retro card's candidate (p-retro) uses",
                      self.problems())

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

    def test_a_rule_the_instruction_file_already_holds_is_not_recommended_again(self):
        # The Dec 5 Grok Build report asked for a fresh-session rule that ~/.claude/CLAUDE.md already held.
        candidate = self.record["candidates"][3]
        self.assertEqual(candidate["card"], "p-long")
        del candidate["existing_rule"]
        self.assertIn("candidate 4 is missing existing_rule", self.problems())
        candidate["existing_rule"] = {"file": "~/.codex/AGENTS.md",
                                      "rule": "Propose a new session when the session has grown long."}
        problems = self.problems()
        self.assertIn("p-long: ~/.codex/AGENTS.md already holds this rule (existing_rule), so the card's evidence "
                      "names AGENTS.md and says the problem kept coming back with the rule in place", problems)
        self.assertTrue(any(p.startswith('p-long: "Ask Codex to set up a rule') for p in problems), problems)
        self.html = self.html.replace(
            "an Atlas sync bug and a pricing page.</div>",
            "an Atlas sync bug and a pricing page. Your AGENTS.md already asks for a new session when one grows "
            "long, and these sessions ran on past it.</div>").replace(
            "Ask Codex to set up a rule that offers a handoff and a fresh session when you switch projects.",
            "Ask Codex to sharpen the new-session line in your AGENTS.md so it names the moment: a switch to another project.")
        self.assertEqual(self.problems(), [])
        for existing in ({"file": "~/.codex/AGENTS.md"}, "AGENTS.md", {"file": "", "rule": "x"}):
            with self.subTest(existing=existing):
                candidate["existing_rule"] = existing
                self.assertIn("kept candidate 4 needs existing_rule as {\"file\": <instruction file>, "
                              "\"rule\": <the line it holds>}, or null", self.problems())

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

    def test_a_row_of_updates_is_not_called_wrong_or_broken(self):
        # MEL-195: installed skills that are only behind their source, in a row the content file didn't mark "update"
        row = '        <tr><td><b>2 installed skills</b> have updates at their source</td><td>Ask Claude Code to update them.</td></tr>\n'
        start = self.html.index('<section id="fix-first">')
        end = self.html.index("</tbody>", start)
        self.html = self.html[:end] + row + self.html[end:]
        unmarked = lambda: any(p.startswith('"2 installed skills have updates at their source') and '"update": true' in p
                               for p in self.problems())
        self.assertTrue(unmarked())
        old = "Second Look confirmed each of these gives wrong information or doesn’t work today, so every session that uses it starts from a mistake. Fix them first."
        self.assertIn(old, self.html)
        marked = self.html.replace(old, "Second Look confirmed each of these gives wrong information, doesn’t work today "
                                        "or has an update at its source. Fix the wrong ones first.")
        self.html = marked
        self.assertFalse(unmarked())
        # with one or two cards, "More to act on" has to say so too
        self.html = marked.replace('<section class="explore briefs-more" aria-labelledby="briefs-more-h" hidden>',
                                   '<section class="explore briefs-more" aria-labelledby="briefs-more-h">')
        self.assertNotEqual(self.html, marked)
        self.assertTrue(unmarked())
        self.html = self.html.replace("Five skills give wrong information or don’t work.",
                                      "Five skills give wrong information or don’t work, and two installed skills have updates.")
        self.assertFalse(unmarked())

    def test_skills_with_only_updates_are_not_counted_as_needing_a_fix(self):
        # MEL-199: the Dec 11 first run said "26 need a fix" above a table of skills that only had updates
        old_note = ("Second Look confirmed each of these gives wrong information or doesn’t work today, so every session "
                    "that uses it starts from a mistake. Fix them first.")
        old_head = "<strong>Five skills give wrong information today, and two of them reach other people.</strong>"
        old_line = "Five need a fix, and two affect work other people see."
        for old in (old_note, old_head, old_line):
            self.assertIn(old, self.html)
        self.html = self.html.replace(old_note, "These installed skills have a newer version at their source. "
                                                "None is confirmed wrong. Update them to stay current.")
        self.html = self.html.replace(old_head, "<strong>Second Look checked 24 skills on Dec 7, and five need a fix.</strong>")
        problems = self.problems()
        self.assertTrue(any(p.startswith("the Skills summary counts the 5 skills in Skills to fix as needing a fix, but 5 of them "
                                         "only have updates") for p in problems), problems)
        self.assertTrue(any(p.startswith("the Overview's Skills line counts the 5 skills") for p in problems), problems)
        self.html = self.html.replace("and five need a fix.", "and five installed skills have updates at their source.")
        self.html = self.html.replace(old_line, "Five installed skills have updates, and two affect work other people see.")
        self.assertEqual([p for p in self.problems() if "Skills" in p], [])

    def test_mixed_skills_to_fix_count_fixes_and_updates_apart(self):
        # one row of installed skills with updates (fill_report.py marks it data-update) beside four confirmed wrong
        row = '<tr><td><b>mermaid-diagrams</b> is missing its main file'
        self.assertIn(row, self.html)
        self.html = self.html.replace(row, '<tr data-update><td><b>mermaid-diagrams</b> has an update at its source').replace(
            "Second Look confirmed each of these gives wrong information or doesn’t work today, so every session that uses it "
            "starts from a mistake. Fix them first.",
            "Second Look confirmed each of these gives wrong information, doesn’t work today or has an update at its source. "
            "Fix the wrong ones first.")
        problems = self.problems()
        self.assertTrue(any(p.startswith("the Skills summary counts the 5 skills") and '"4 need a fix, and 1 installed skills have updates"' in p
                            for p in problems), problems)
        self.assertTrue(any(p.startswith("the Overview's Skills line counts the 5 skills") for p in problems), problems)
        self.html = self.html.replace("Five skills give wrong information today, and two of them reach other people.",
                                      "Four skills give wrong information today, two of them reach other people, and one installed skill has an update.")
        self.html = self.html.replace("Five need a fix, and two affect work other people see.",
                                      "Four need a fix, and one installed skill has an update.")
        self.assertEqual([p for p in self.problems() if "Skills" in p], [])
        # "five need a fix" counts the update with the fixes
        self.html = self.html.replace("Four need a fix, and one installed skill has an update.",
                                      "Five need a fix: four are wrong and one installed skill has an update.")
        self.assertTrue(any(p.startswith("the Overview's Skills line counts the 5 skills") for p in self.problems()))

    def test_worth_a_look_issue_names_its_skill(self):
        # MEL-199: a row named resume-skill only in its next step, so the Issue column didn't say which skill it was
        old = "<tr><td>commit-message and pdf-tools are behind their source.</td>"
        self.assertIn(old, self.html)
        self.html = self.html.replace(old, "<tr><td>Two skills are behind their source.</td>")
        problems = self.problems()
        for name in ("commit-message", "pdf-tools"):
            self.assertIn(f"skills.look names {name}, but no Worth a look issue cell names it; the issue names its skill, "
                          "so a reader scanning the Issue column can tell which skill a row is about", problems)
        self.html = self.html.replace("<tr><td>Two skills are behind their source.</td>",
                                      '<tr><td data-label="Issue">commit-message and pdf-tools are behind their source.</td>')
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
        self.assertIn("kept candidates cite 18 sessions but only 3 were opened; a finding rests on sessions opened in full", self.problems())

    def evidence_file(self, name="collect.json", ids=("claude_code:00000001", "codex:00000002", "claude_code:00000003",
                                                      "claude_code:00000004", "claude_code:00000005"), **preflight):
        """A saved collect.py output holding only what the checker reads: the session list and the dates."""
        sample = json.loads((Path(__file__).parent / "fixtures/sample-collector.json").read_text())["routines"]
        requests = [line.split(" ")[0] for lines in sample["openers"].values() for line in lines]   # what the sample's routines card cites
        listed = {}
        for evidence in (*ids, *requests):
            source, short = evidence.split(":")
            listed[source] = (listed.get(source, "") + " " + short).strip()
        dates = dict(zip(("from", "to"), self.record["review"]["window"]), all_history=False)
        path = self.folder / name
        path.write_text(json.dumps({"preflight": {**dates, **preflight}, "session_ids": listed, "routines": sample}))
        return path

    def problems_with(self, *evidence):
        self.path.write_text(json.dumps(self.record))
        return check.candidate_problems(self.html, self.path, [str(p) for p in evidence])

    def history_with(self, window_blocks=None, **apps):
        """The two saved runs, the all-history one with a cube of these per-app counts, each split over two weeks."""
        window, history = self.evidence_file(), self.evidence_file("history.json", **{"from": "1969-12-31", "all_history": True})
        window.write_text(json.dumps({**json.loads(window.read_text()), **(window_blocks or {})}))
        rows = [{"week": week, "source": app, "category": "coding", "project": "",
                 **{key: value - value // 2 if week == "2026-11-16" else value // 2 for key, value in counts.items()}}
                for app, counts in apps.items() for week in ("2026-11-16", "2026-11-23")]
        history.write_text(json.dumps({**json.loads(history.read_text()), "cube": rows}))
        return window, history

    def name_apps(self, card, apps):
        self.html, n = re.subn(rf'(<article id="{card}" class="icard">.*?<p class="ic-tags"><span class="conf \w+">\w+</span> )[^<]*',
                               rf"\g<1>{apps}", self.html, count=1, flags=re.S)
        self.assertEqual(n, 1)

    def app_problems(self, card, *paths):
        return [p for p in self.problems_with(*paths) if p.startswith(f"{card} names ") and "don't show the habit" in p]

    BRIEFS = {"claude_code": {"sessions": 60, "briefable": 50, "briefed": 12}, "cursor": {"sessions": 36, "briefable": 36, "briefed": 5},
              "antigravity": {"sessions": 2, "briefable": 2, "briefed": 2}}
    CHECKS = {"claude_code": {"sessions": 60, "build": 40, "checked": 6, "logged": 60}, "cursor": {"sessions": 36, "build": 23, "checked": 0},
              "codex": {"sessions": 5, "build": 1, "checked": 1, "logged": 5}, "antigravity": {"sessions": 2, "build": 0, "checked": 0}}

    def carry_nothing(self):
        """Make the sample's carried briefing card a new one."""
        self.html = self.html.replace('<span class="pill ok carried">From your last review</span> ', "")

    def test_a_briefing_card_names_only_apps_with_unbriefed_sessions(self):
        self.carry_nothing()
        paths = self.history_with(**self.BRIEFS)
        self.name_apps("p-brief", "Claude Code, Grok Build, Antigravity")
        self.assertEqual(self.app_problems("p-brief", *paths), [
            "p-brief names Antigravity, but its sessions don't show the habit: 2 of 2 new-work sessions started with a brief. "
            "Take Antigravity off the card's apps; a card names only the apps its evidence comes from"])
        self.name_apps("p-brief", "Claude Code, Grok Build")
        self.assertEqual(self.app_problems("p-brief", *paths), [])

    def test_an_output_checking_card_names_only_apps_with_unchecked_build_sessions(self):
        paths = self.history_with({"agent_checks": {"agent_checked": 30, "sessions_with_edits": 36, "shipped_checked": 6, "sessions_shipped": 16}}, **self.CHECKS)
        self.record["candidates"][2].update(evidence=["claude_code:00000001", "claude_code:00000003"], already_done=[7, 64])
        self.name_apps("p-trust", "Claude Code, Codex, Grok Build, Antigravity")
        found = self.app_problems("p-trust", *paths)
        self.assertEqual([p.split(". Take")[0] for p in found], [
            "p-trust names Codex, but its sessions don't show the habit: 1 of 1 build session asked for a check",
            "p-trust names Antigravity, but its sessions don't show the habit: 0 of 0 build sessions asked for a check"])
        self.name_apps("p-trust", "Claude Code, Grok Build")
        self.assertEqual(self.app_problems("p-trust", *paths), [])

    def test_a_card_on_the_agents_own_checks_is_held_to_those(self):
        apps = {"claude_code": {"logged": 60, "edited": 40, "agent_checked": 40, "unchecked_ships": 3, "build": 40, "checked": 40},
                "codex": {"logged": 5, "edited": 4, "agent_checked": 4, "unchecked_ships": 0, "build": 4, "checked": 0},
                "cursor": {"sessions": 36, "build": 23, "checked": 0}}
        paths = self.history_with({"agent_checks": {"shipped_checked": 6, "sessions_shipped": 16}}, **apps)
        # Claude Code shipped unchecked work; Grok Build logs no tool calls, so nothing counts its ships
        self.name_apps("p-trust", "Claude Code, Codex, Grok Build")
        wanted = ["p-trust names Codex, but its sessions don't show the habit: 4 of 4 sessions with edits ran a check"]
        self.assertEqual([p.split(". Take")[0] for p in self.app_problems("p-trust", *paths)], wanted)
        # the same card citing its sessions is known by the ships it gives as already_done
        self.record["candidates"][2].update(evidence=["claude_code:00000001", "claude_code:00000003"], already_done=[6, 16])
        self.assertEqual([p.split(". Take")[0] for p in self.app_problems("p-trust", *paths)], wanted)

    def test_habits_with_no_count_per_app_are_left_alone(self):
        self.carry_nothing()
        everyone = "Claude Code, Codex, Grok Build, Antigravity"
        for card in ("p-rules", "p-long", "p-model", "p-retry"):
            self.name_apps(card, everyone)
        self.name_apps("p-brief", "Claude Code, Grok Build")
        self.name_apps("p-trust", "Claude Code")
        paths = self.history_with(**{**self.BRIEFS, "codex": {"sessions": 5, "briefable": 0, "briefed": 0}})
        self.assertFalse(any("don't show the habit" in p for p in self.problems_with(*paths)))
        # an app the run has no rows for has no count either
        self.name_apps("p-brief", "Claude Code, ChatGPT")
        self.assertEqual(self.app_problems("p-brief", *paths), [])
        # one card for two habits: the one with no count may be where the app's evidence is
        self.name_apps("p-brief", everyone)
        self.assertEqual(len(self.app_problems("p-brief", *paths)), 2)
        self.record["candidates"].append({**self.record["candidates"][1], "id": "c9", "area": "corrections"})
        self.assertEqual(self.app_problems("p-brief", *paths), [])

    def test_a_card_with_last_reviews_evidence_keeps_its_apps(self):
        # the sample's p-brief has the "From your last review" pill
        self.html = self.html.replace("Claude Code, Codex, Grok Build, claude.ai</p></div>", "Claude Code, Antigravity</p></div>")
        paths = self.history_with(**self.BRIEFS)
        self.assertEqual(len(self.app_problems("p-brief", *paths)), 1)
        self.record["candidates"][1]["from_last_review"] = "2026-11-15"
        self.assertEqual(self.app_problems("p-brief", *paths), [])

    def test_cited_sessions_are_ones_the_collector_listed(self):
        self.assertEqual(self.problems_with(self.evidence_file()), [])
        self.record["candidates"][1]["evidence"] = ["claude_code:00000001", "codex:0badc0de", "claude_code:deadbeef"]
        self.assertTrue(any(p.startswith(
            "kept candidate 2 cites 2 session IDs the collector didn't list for this review: codex:0badc0de, claude_code:deadbeef.")
            for p in self.problems_with(self.evidence_file())))
        # a sample the collector printed counts, a dropped candidate isn't checked, and a chat ID isn't a collector ID
        sampled = json.loads(self.evidence_file().read_text())
        sampled["corrections"] = {"samples": [{"id": "codex:0badc0de"}, {"id": "claude_code:deadbeef"}]}
        (self.folder / "collect.json").write_text(json.dumps(sampled))
        self.record["candidates"].append({"id": "c7", "area": "briefing", "pattern": "One-off.", "decision": "dropped",
                                          "reason": "Seen once.", "evidence": ["codex:ffffffff"]})
        self.record["candidates"][5]["evidence"] += ["claude_ai:6f1c2a9e-0d4b-4c57-9a55-2f0c8f6f2b10"]
        self.assertEqual(self.problems_with(self.folder / "collect.json"), [])

    def test_review_window_is_the_dates_the_collector_read(self):
        self.assertEqual(self.problems_with(self.evidence_file()), [])
        first_session = [p for p in self.problems_with(self.evidence_file(**{"from": "2025-11-29"}))]
        self.assertEqual(first_session, [
            'review.window is ["2026-11-16", "2026-11-29"], but the collector read 2025-11-29 to 2026-11-29. Use the '
            "collector's dates (preflight.from and preflight.to) in the record and in the report's coverage line"])
        history = self.evidence_file("history.json", **{"from": "1969-12-31", "all_history": True})
        self.assertEqual(self.problems_with(self.evidence_file(), history), [])
        self.assertTrue(any(p.startswith("--evidence has only an --all-history run") for p in self.problems_with(history)))

    def test_history_run_adds_sessions_only_for_apps_the_window_run_did_not_read(self):
        window = self.evidence_file()
        older = ("claude_code:0000a01d", "claude_ai:0000e7b0")
        history = self.evidence_file("history.json", ids=("claude_code:00000001", "codex:00000002", "claude_code:00000003",
                                                          "claude_code:00000004", "claude_code:00000005", *older),
                                     **{"from": "1969-12-31", "all_history": True})
        self.record["candidates"][1]["evidence"] = ["claude_ai:0000e7b0", "codex:00000002"]   # an export only the history run read
        self.assertEqual(self.problems_with(window, history), [])
        self.record["candidates"][1]["evidence"] = ["claude_code:0000a01d", "codex:00000002", "codex:0000dead"]
        self.assertEqual(self.problems_with(window, history), [
            "kept candidate 2 cites 1 session from before the review window: claude_code:0000a01d. Dated evidence stays inside "
            "the window, so cite sessions the review-window run lists, or drop the candidate",
            "kept candidate 2 cites 1 session ID the collector didn't list for this review: codex:0000dead. "
            "Copy IDs from the collector's output (its samples or session_ids), or drop the candidate"])
        # an app the window run read but found no sessions for is still an app it read
        self.record["candidates"][1]["evidence"] = ["cursor:0000c0de", "codex:00000002"]
        history = self.evidence_file("history.json", ids=("codex:00000002", "cursor:0000c0de"), **{"from": "1969-12-31", "all_history": True})
        self.assertEqual(self.problems_with(window, history), [])
        data = json.loads(window.read_text())
        data["scope"] = {"sources": [{"id": "cursor", "state": "logs"}, {"id": "claude_ai", "state": "missing"}]}
        window.write_text(json.dumps(data))
        self.assertTrue(self.problems_with(window, history)[0].startswith("kept candidate 2 cites 1 session from before the review window: cursor:0000c0de"))

    def test_evidence_file_must_come_from_this_collector(self):
        old = self.folder / "old.json"
        old.write_text(json.dumps({"preflight": {"from": "2026-11-16", "to": "2026-11-29"}}))
        self.assertEqual(self.problems_with(old), [
            f"--evidence {old} has no session_ids or preflight; run this version's collect.py again with --out"])
        self.assertTrue(self.problems_with(self.folder / "absent.json")[0].endswith(
            "is missing or isn't JSON; save the collector's output with collect.py --out"))

    def test_candidates_on_one_card_share_evidence(self):
        retry = self.record["candidates"][5]
        retry["card"] = "p-brief"
        merged = [p for p in self.problems() if "holds kept candidates" in p]
        self.assertEqual(merged, [
            "pattern card p-brief holds kept candidates 2 and 6, which cite no evidence in common. A merged card rests on "
            "shared sessions: give each candidate its own card, or cite the sessions they share"])
        retry["evidence"].append("claude_code:00000001")
        self.assertEqual([p for p in self.problems() if "holds kept candidates" in p], [])
        self.record["candidates"][3]["card"] = "p-brief"
        self.assertTrue(any(p.startswith("pattern card p-brief holds kept candidates 2 and 4 and 6, and 4 cites no evidence the others cite.")
                            for p in self.problems()))

    def test_local_review_must_pass_the_collector_output(self):
        self.path.write_text(json.dumps(self.record))
        report = self.folder / "report.html"
        report.write_text(self.html)
        run = lambda *more: subprocess.run(
            [sys.executable, str(SCRIPTS / "check_report.py"), str(report), "--candidates", str(self.path), *more],
            capture_output=True, text=True).stdout
        self.assertIn("--evidence is required for a local review", run())
        self.assertNotIn("--evidence is required", run("--evidence", str(self.evidence_file())))
        self.record["review"].update(app="claude.ai", sessions={"listed": 203, "opened": 70})
        self.path.write_text(json.dumps(self.record))
        self.assertNotIn("--evidence is required", run())

    def test_collector_lists_every_session_in_the_window(self):
        home = self.folder / "home"
        ids = []
        for source, sid, age in (("claude_code", "recent", 2), ("codex", "other-app", 30), ("claude_code", "old", 24 * 40)):
            path = home / (".claude/projects/synthetic" if source == "claude_code" else ".codex/sessions/synthetic") / f"{sid}.jsonl"
            timestamp = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=age)).isoformat()
            event = ({"type": "user", "cwd": str(home), "timestamp": timestamp, "message": {"role": "user", "content": "Fix the header."}}
                     if source == "claude_code" else
                     {"type": "event_msg", "timestamp": timestamp, "payload": {"type": "user_message", "message": "Fix the footer.", "cwd": str(home)}})
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(event) + "\n")
            ids.append(hashlib.sha1(sid.encode()).hexdigest()[:8])
        out = self.folder / "window.json"
        subprocess.run([sys.executable, str(SCRIPTS / "collect.py"), "--home", str(home), "--days", "14", "--out", str(out)],
                       capture_output=True, text=True, check=True)
        data = json.loads(out.read_text())
        self.assertEqual(data["session_ids"], {"claude_code": ids[0], "codex": ids[1]})
        today = dt.datetime.now().astimezone().date()
        self.assertEqual(data["preflight"]["all_history"], False)
        self.assertEqual([data["preflight"]["from"], data["preflight"]["to"]],
                         [(dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=14)).astimezone().date().isoformat(), today.isoformat()])
        self.record["review"]["window"] = [data["preflight"]["from"], data["preflight"]["to"]]
        self.record["candidates"][1]["evidence"] = [f"claude_code:{ids[0]}", f"codex:{ids[1]}"]
        self.record["candidates"][5]["evidence"] = [f"claude_code:{ids[0]}", f"claude_code:{ids[2]}"]
        self.assertEqual([p for p in self.problems_with(out) if p.startswith("kept candidate 6")], [
            f"kept candidate 6 cites 1 session ID the collector didn't list for this review: claude_code:{ids[2]}. "
            "Copy IDs from the collector's output (its samples or session_ids), or drop the candidate"])

    def test_one_card_with_dropped_candidates_passes(self):
        for candidate in self.record["candidates"][1:]:
            card = candidate.pop("card", None)
            candidate.update(decision="dropped", reason="Evidence was thin.")
            self.html = re.sub(rf'<article id="{card}" class="icard">.*?</article>',
                               "", self.html, flags=re.S)
        self.html = re.sub(r"const LIMIT_RECS = .*?;", "const LIMIT_RECS = {};", self.html)
        self.html = re.sub(r' <a href="#p-brief">See card \d+</a>', "", self.html)  # its card from the last review is gone too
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
        self.assertEqual(result.stdout.strip(), "Design check passed.")

    def one_card(self):
        """The sample cut down to its first card, with the other candidates dropped."""
        for candidate in self.record["candidates"][1:]:
            card = candidate.pop("card", None)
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

    def test_inventory_alone_is_no_skill_check_on_a_local_review(self):
        every = self.record["skills"]["fix"] + self.record["skills"]["look"]
        self.record["skills"].update(checked=len(every), checks=["inventory"])   # no skill left to count as up to date
        self.assertTrue(any(p.startswith("skills.checks lists only the inventory, which shows which skills exist") for p in self.problems()))
        self.record["review"]["app"] = "claude.ai"
        self.assertFalse(any(p.startswith("skills.checks lists only the inventory") for p in self.problems()))

    def test_every_skill_unverified_is_no_skill_check_on_a_local_review(self):
        empty = '<div class="part page" id="part-3" data-skills-state="available"><div class="part-head">' \
                '<h2>Keep your skills current</h2><p class="headline">The freshness check is incomplete.</p>' \
                '<p class="part-meta">146 skill names were inventoried.</p></div></div>\n'
        self.html = re.sub(r'<div class="part page" id="part-3".*?(?=<div class="part page" id="part-1")', lambda _: empty, self.html, flags=re.S)
        names = [f"skill-{n}" for n in range(146)]
        self.record["skills"] = {"checked": 146, "fix": [], "look": [], "unverified": names, "checks": ["inventory"], "fixed_by_card": {}}
        self.assertTrue(any(p.startswith("skills.checks lists only the inventory, which shows which skills exist") for p in self.problems()))
        self.record["skills"]["checks"] = ["inventory", "fact_check", "health_check"]   # named, but nothing came of them
        self.assertTrue(any(p.startswith("all 146 skills are in skills.unverified, so the skill check reached none of them") for p in self.problems()))
        self.record["review"]["app"] = "claude.ai"
        self.assertFalse(any("skills.unverified, so the skill check" in p for p in self.problems()))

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

    def test_coverage_line_starts_on_the_first_saved_session(self):
        # MEL-200: a year's window when the apps kept less. The Habits page says history starts on the first saved session,
        # so the Overview starts there too, never on a window day with nothing saved before it
        cube = [{"week": "2026-11-23", "source": "codex", "category": "coding", "sessions": 2,
                 "days": [{"date": "2026-11-24", "sessions": 2}]}]
        self.html = self.html.replace("const CUBE = sampleCube();", f"const CUBE = {json.dumps(cube)};")
        # a report filled before first_day existed: the earliest week with sessions stands in for it
        self.html = self.html.replace('"first_day": "2025-12-01", ', "")
        started = ("the coverage line starts on the window's first day, but the first saved session is in the week of Nov 23, 2026, "
                   "and the Habits page starts there; start the line on SCOPE.first_day (fill_report.py writes it)")
        self.assertIn(started, self.problems())
        self.html = self.html.replace("This review reads your sessions from Nov 16 to Nov 29, since your last review.",
                                      "This review reads your sessions from Nov 24 to Nov 29, since your last review. Your apps kept nothing older.")
        self.assertEqual(self.problems(), [])
        # with SCOPE.first_day the day is exact
        self.html = self.html.replace('const SCOPE = {"retention_days": 30, ', 'const SCOPE = {"retention_days": 30, "first_day": "2026-11-25", ')
        self.assertIn(started.replace("in the week of Nov 23, 2026", "on Nov 25, 2026"), self.problems())
        self.html = self.html.replace("from Nov 24 to Nov 29", "from Nov 25 to Nov 29")
        self.assertEqual(self.problems(), [])

    def test_claude_ai_sample_coverage_line_is_accepted(self):
        line = re.search(r'<p class="def report-span">.*?</p>', self.html).group(0)
        self.html = self.html.replace(line, '<p class="def report-span">This review reads a sample of your claude.ai sessions '
                                            'from Nov 3 to Nov 27, and skills were checked on Nov 29.</p>')
        self.assertEqual(self.problems(), [])


class StrongSignalTests(unittest.TestCase):
    """The record against the numbers in the collector's saved output (check_report.py --evidence)."""

    def setUp(self):
        self.record = json.loads(SAMPLE_CANDIDATES.read_text())
        self.data = json.loads(SAMPLE_COLLECTOR.read_text())
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def files(self):
        evidence, record = self.folder / "evidence.json", self.folder / "candidates.json"
        evidence.write_text(json.dumps(self.data))
        record.write_text(json.dumps(self.record))
        return evidence, record

    def problems(self):
        return check.signal_problems(self.record, [self.files()[0]])

    def test_sample_record_considers_every_signal_in_the_sample_output(self):
        self.assertEqual(self.problems(), [])
        self.assertEqual(check.evidence_problems("", self.record, [self.files()[0]]), [])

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
                self.record = json.loads(SAMPLE_CANDIDATES.read_text())
                self.record["candidates"] = [c for c in self.record["candidates"] if c["evidence"][0] not in ("delegation", "limits")]
                self.data = json.loads(SAMPLE_COLLECTOR.read_text())
                self.data["limits"]["apps"][0]["since_review"] = 0
                change(self.data)
                self.assertEqual(self.problems(), [f"no candidate considers a strong signal: {what}. Record one "
                                                   + (f"in the {area} area, or one citing {evidence[0].split('.')[0]}" if area else f"citing {evidence[0]}")
                                                   + ", kept or dropped with its reason"])
                self.record["candidates"].append({"id": "c7", "area": area or "usage", "pattern": "Considered.", "evidence": evidence,
                                                  "decision": "dropped", "reason": "Read the samples; nothing recurring."})
                self.assertEqual(self.problems(), [])

    def test_an_area_the_collector_has_data_for_is_read(self):
        self.record["areas"]["briefing"] = {"status": "not_available", "note": "Did not validate briefing labels against the original sessions."}
        self.record["areas"]["usage"] = {"status": "not_available", "note": "Skipped."}
        self.assertEqual(self.problems(), [
            "area briefing is not_available, but the collector read 40 new-work sessions with a briefed rate (last_4_weeks.briefed). "
            "Read it and mark the area checked, with what you read in its note; not_available is for an area the collector has nothing on",
            "area usage is not_available, but the collector read 60 sessions with usage numbers (usage). "
            "Read it and mark the area checked, with what you read in its note; not_available is for an area the collector has nothing on"])
        self.data["label_samples"] = [{"source": "codex", "briefed": True}] * 12
        self.assertIn("12 labeled session starts (label_samples)", self.problems()[0])
        del self.data["label_samples"], self.data["last_4_weeks"], self.data["usage"]
        self.assertEqual(self.problems(), [])   # nothing collected for the area: not_available stands
        self.record["areas"]["repeat_work"] = {"status": "not_available", "note": "No eligible openers."}
        self.assertTrue(self.problems()[0].startswith("area repeat_work is not_available, but the collector read"))
        self.data["automation"]["opener_sample"] = {}
        self.assertEqual(self.problems(), [])
        self.data["preflight"]["all_history"] = True
        self.record["areas"]["corrections"] = {"status": "not_available", "note": "Skipped."}
        self.assertEqual(self.problems(), [])   # areas are judged over the review window

    def test_signals_the_sample_covers_fail_once_their_candidate_is_gone(self):
        del self.record["candidates"][3:5]   # long sessions, model choice
        del self.record["candidates"][1]     # briefing
        signals = [p.split(": ", 1)[1].split(" (")[0] for p in self.problems()]
        self.assertEqual(signals, ["very long sessions took 62% of usage", "40% of 40 new-work sessions started with a brief in the last 4 weeks",
                                   "light sessions on the strongest model took 11% of usage"])

    def test_quiet_numbers_ask_for_nothing_and_a_history_run_adds_only_four_week_numbers(self):
        self.record["candidates"] = []
        loud = self.problems()
        self.assertEqual(len(loud), 4)
        self.data["preflight"]["all_history"] = True
        self.assertEqual([p.split(": ", 1)[1].split(" (")[0] for p in self.problems()],
                         ["40% of 40 new-work sessions started with a brief in the last 4 weeks"])
        self.data["preflight"]["all_history"] = False
        self.data["usage"].update(long_share=0.09)
        self.data["usage"]["strongest_light"]["light_share"] = 0.04
        self.data["limits"]["apps"][0]["since_review"] = 0
        self.data["last_4_weeks"]["briefed"].update(now=0.2, sessions_now=9)
        self.assertEqual(self.problems(), [])
        self.data = {"preflight": self.data["preflight"], "session_ids": self.data["session_ids"]}
        self.assertEqual(self.problems(), [])

    def test_four_week_numbers_are_read_from_the_history_run(self):
        """The saved review-window run has no 4-week numbers; the --all-history --trend run does."""
        window = {k: v for k, v in self.data.items() if k != "last_4_weeks"}
        history = {**self.data, "preflight": {**self.data["preflight"], "all_history": True}}
        history["usage"] = {**history["usage"], "long_share": 0.9}
        paths = []
        for name, data in (("window.json", window), ("history.json", history)):
            paths.append(self.folder / name)
            paths[-1].write_text(json.dumps(data))
        del self.record["candidates"][1]     # briefing
        del self.record["candidates"][2]     # long sessions (c4, after the delete above)
        self.assertEqual([p.split(": ", 1)[1].split(" (")[0] for p in check.signal_problems(self.record, paths[:1])],
                         ["very long sessions took 62% of usage"])
        self.assertEqual([p.split(": ", 1)[1].split(" (")[0] for p in check.signal_problems(self.record, paths)],
                         ["very long sessions took 62% of usage", "40% of 40 new-work sessions started with a brief in the last 4 weeks"])
        self.assertEqual(len(check.signal_problems(self.record, [SAMPLE_COLLECTOR, paths[1]])), 2)

    def test_checker_reads_the_signals_from_the_evidence_file(self):
        run = lambda evidence, record: subprocess.run(
            [sys.executable, str(SCRIPTS / "check_report.py"), check.DEFAULT_TEMPLATE, "--candidates", str(record),
             "--evidence", str(evidence)], capture_output=True, text=True)
        result = run(SAMPLE_COLLECTOR, SAMPLE_CANDIDATES)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, "Design check passed."), result.stdout + result.stderr)
        self.data["usage"]["long_share"] = 0.81
        self.record["candidates"][3]["evidence"] = ["usage.models"]
        result = run(*self.files())
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertIn("no candidate considers a strong signal: very long sessions took 81% of usage (usage.long_share). "
                      "Record one citing usage.long_share, kept or dropped with its reason", result.stdout)


class SkillFileTests(unittest.TestCase):
    """SKILL.md is longer than one read returns in some apps, so it opens by saying how to read all of it."""
    PART = 250             # lines per part, as SKILL.md gives them
    PART_CHARS = 36000     # a Codex read was cut off at about 41,000 characters (Dec 4, 2026 review)

    def setUp(self):
        self.lines = (SCRIPTS.parent / "SKILL.md").read_text().split("\n")

    def test_the_opening_says_to_read_the_whole_file_in_parts(self):
        opening = "\n".join(self.lines[:25])
        self.assertIn("**Read this whole file before you run anything.**", opening)
        self.assertIn(f"Read it in parts of {self.PART} lines", opening)
        self.assertIn(f"`sed -n '1,{self.PART}p' SKILL.md`", opening)

    def test_the_stated_length_stays_close_to_the_real_one(self):
        said = re.search(r"It is about ([\d,]+) lines", "\n".join(self.lines[:25]))
        self.assertTrue(said)
        stated = int(said[1].replace(",", ""))
        self.assertLessEqual(abs(stated - len(self.lines)), stated * 0.1, f"SKILL.md has {len(self.lines)} lines; update its opening")

    def test_each_part_fits_in_one_read(self):
        sizes = [sum(len(line) + 1 for line in self.lines[i:i + self.PART]) for i in range(0, len(self.lines), self.PART)]
        self.assertLessEqual(max(sizes), self.PART_CHARS, f"a {self.PART}-line part of SKILL.md runs to {max(sizes)} characters; use smaller parts")


if __name__ == "__main__":
    unittest.main()
