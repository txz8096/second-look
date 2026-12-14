import copy
import html
import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "plugins/second-look/skills/second-look"
spec = importlib.util.spec_from_file_location("report_content", SKILL / "scripts/report_content.py")
report_content = importlib.util.module_from_spec(spec)
spec.loader.exec_module(report_content)

SAMPLE = json.loads((ROOT / "tests/fixtures/sample-report.content.json").read_text())
CANDIDATES = json.loads((ROOT / "tests/fixtures/sample-candidates.json").read_text())
TEMPLATE = html.unescape((SKILL / "report-template.html").read_text())


def sample():
    return copy.deepcopy(SAMPLE)


def first_review(content):
    content["review"]["first_review"] = True
    content["overview"]["follow_up"] = None
    for card in content["recommendations"]["cards"]:
        card.pop("from_last_review", None)  # a first review has no last review to bring a card back from
    return content


def claude_ai(content):
    content["review"]["platform"] = "claude_ai"
    content["overview"]["state"] = "sampled"
    content["overview"]["includes"] = {"line": "24 sessions from claude.ai · Mar 31–Dec 3", "rows": [{"kind": "Writing", "sessions": 9}], "note": None}
    del content["overview"]["explore"]["habits"]
    content["habits"].update(automate=[], limit_recs={}, scope=[{"id": "claude_ai", "state": "sampled", "sessions": 24, "from": "2026-03-31", "to": "2026-12-03"}])
    content["settings"] = {"schedule": None}
    content["notes_for_next_review"] = "# Second Look profile\ncadence: not set"
    return content


class SampleTests(unittest.TestCase):
    def test_sample_report_passes_with_its_candidate_record(self):
        self.assertEqual(report_content.validate(sample(), CANDIDATES), [])

    def test_sample_matches_the_template(self):
        """The fixture is the template's sample written as content; it must not drift from it."""
        for card in SAMPLE["recommendations"]["cards"]:
            self.assertIn(f'id="{card["id"]}"', TEMPLATE)
            self.assertIn(card["title"], TEMPLATE)
            self.assertIn(card["recommendation"]["prompt"], TEMPLATE)
        for row in SAMPLE["skills"]["fix"] + SAMPLE["skills"]["look"]:
            rec = row.get("fix") or row.get("next")
            self.assertIn(rec["prompt"], TEMPLATE)
        self.assertIn(SAMPLE["overview"]["summary"]["lead"], TEMPLATE)

    def test_example_in_the_reference_passes(self):
        doc = (SKILL / "references/report-content.md").read_text()
        example = doc.split("## Example", 1)[1].split("```json", 1)[1].split("```", 1)[0]
        self.assertEqual(report_content.validate(json.loads(example)), [])

    def test_claude_ai_sample_passes(self):
        self.assertEqual(report_content.validate(claude_ai(sample())), [])


class ProblemTests(unittest.TestCase):
    def problems(self, content, candidates=None):
        return "\n".join(report_content.validate(content, candidates))

    def test_retro_card_comes_last_and_shows_no_saving(self):
        c = sample()
        cards = c["recommendations"]["cards"]
        self.assertEqual(cards[-1]["id"], "p-retro")
        cards.insert(0, cards.pop())
        cards[0]["recommendation"]["saves"] = {"text": "Saves about an hour", "how": None}
        out = self.problems(c)
        self.assertIn("recommendations.cards[0].id: p-retro is the project retro card, which always comes last", out)
        self.assertIn("recommendations.cards[0].recommendation.saves: should be null on p-retro", out)

    def test_other_cards_still_need_a_saving(self):
        c = sample()
        c["recommendations"]["cards"][0]["recommendation"]["saves"] = None
        self.assertIn("recommendations.cards[0].recommendation.saves: should be an object", self.problems(c))

    def test_html_in_reader_text_fails(self):
        c = sample()
        c["recommendations"]["cards"][0]["summary"] = "Your rules are <strong>missing</strong> in Codex."
        self.assertIn("recommendations.cards[0].summary: has HTML (<strong>)", self.problems(c))

    def test_prompt_keeps_html_as_written(self):
        c = sample()
        c["recommendations"]["cards"][0]["recommendation"]["prompt"] = "Wrap the title in <h1> on the pricing page."
        self.assertEqual(self.problems(c), "")

    def test_a_less_than_sign_in_text_is_fine(self):
        c = sample()
        c["recommendations"]["cards"][0]["evidence"]["text"] += " Sessions with <5 messages are left out."
        self.assertEqual(self.problems(c), "")

    def test_long_prompt_fails(self):
        c = sample()
        c["skills"]["fix"][0]["fix"]["prompt"] = "x" * 1801
        self.assertIn("skills.fix[0].fix.prompt: the prompt is 1,801 characters", self.problems(c))

    # the word rules check_report.py applies to the filled page, run on the field they come from

    def test_banned_word_names_its_field(self):
        c = sample()
        c["recommendations"]["cards"][0]["summary"] += " A robust rule set helps."
        self.assertIn('recommendations.cards[0].summary: has "robust": a banned word', self.problems(c))

    def test_a_name_in_backticks_or_their_quoted_words_pass(self):
        c = sample()
        c["recommendations"]["cards"][0]["summary"] += " Your `robust-chat` skill and “a robust chat” stay as they are."
        self.assertEqual(self.problems(c), "")

    def test_a_quote_is_their_own_words(self):
        c = sample()
        c["recommendations"]["cards"][0]["evidence"]["quote"] = "make this chat robust"
        self.assertEqual(self.problems(c), "")

    def test_contrast_names_its_field(self):
        c = sample()
        c["recommendations"]["headline"]["body"] = "It shows patterns, not trends."
        self.assertIn('recommendations.headline.body: "It shows patterns, not trends" sets up a contrast', self.problems(c))

    def test_a_rule_name_can_hold_a_contrast(self):
        c = sample()
        c["recommendations"]["cards"][0]["rule_comparison"] = {
            "apps": ["Codex", "Claude Code"], "rows": [{"rule": "Show the diff, not a recap", "has": ["no", "yes"]}]}
        self.assertEqual(self.problems(c), "")

    def test_prompt_mid_session_names_its_field(self):
        c = sample()
        c["recommendations"]["cards"][0]["recommendation"]["prompt"] = "As we discussed, save these rules."
        self.assertIn('recommendations.cards[0].recommendation.prompt: the prompt reads as if a session is under way ("As we discussed")',
                      self.problems(c))

    def test_claude_ai_prompt_cant_ask_to_save(self):
        c = sample()
        rec = c["recommendations"]["cards"][0]["recommendation"]
        rec["prompt"] = "Update my skill with these rules."
        self.assertEqual(self.problems(c), "")
        rec.update(app="copy", app_name="claude.ai")
        self.assertIn('recommendations.cards[0].recommendation.prompt: a claude.ai chat can\'t do this ("Update my skill")', self.problems(c))

    def test_hedged_count_names_the_evidence(self):
        c = sample()
        c["recommendations"]["cards"][0]["evidence"]["text"] = "You retyped rules in at least 5 sessions in the last 4 weeks."
        self.assertIn('recommendations.cards[0].evidence.text: "at least 5 sessions" hedges a count', self.problems(c))

    def test_summary_date_missing_from_the_evidence(self):
        c = sample()
        c["recommendations"]["cards"][0]["summary"] += " It started on Oct 14."
        self.assertIn("recommendations.cards[0].summary: the summary gives Oct 14, which the Evidence fold doesn't", self.problems(c))

    def test_evidence_needs_a_count_and_a_time(self):
        c = sample()
        c["recommendations"]["cards"][0]["evidence"]["text"] = "You retyped your rules often."
        self.assertIn("recommendations.cards[0].evidence.text: the Evidence fold needs a count and when it happened", self.problems(c))

    def test_saves_line_that_reads_as_a_task(self):
        c = sample()
        c["recommendations"]["cards"][0]["recommendation"]["saves"]["text"] = "Track how often you retype rules"
        self.assertIn("recommendations.cards[0].recommendation.saves.text: reads as a task", self.problems(c))

    def test_unknown_habit_term_fails(self):
        c = sample()
        c["recommendations"]["cards"][1]["evidence"]["text"] += " {{vibes}} went up."
        self.assertIn("{{vibes}} isn't a habit with a fixed definition", self.problems(c))

    def test_unclosed_term_fails(self):
        c = sample()
        c["recommendations"]["cards"][1]["summary"] += " Your {{restarts went up."
        self.assertIn("unclosed habit term mark", self.problems(c))

    def test_link_to_a_missing_card_fails(self):
        c = sample()
        c["skills"]["fix"][1]["why"] = "[Recommendation 9](#p-nothing) works better with it."
        self.assertIn("links to #p-nothing, which isn't in the report", self.problems(c))

    def test_link_to_a_card_and_an_https_page_pass(self):
        c = sample()
        c["skills"]["fix"][1]["why"] = "[Recommendation 3](#p-trust) works better with it, per the [release notes](https://example.com/notes)."
        self.assertEqual(self.problems(c), "")

    def test_link_with_another_scheme_fails(self):
        c = sample()
        c["skills"]["fix"][1]["why"] = "See [this](http://example.com/notes)."
        self.assertIn("link to a place in the report", self.problems(c))

    def test_unknown_chip_fails(self):
        c = sample()
        c["recommendations"]["cards"][0]["sure"] = "Certain"
        self.assertIn('recommendations.cards[0].sure: is "Certain"; use one of Sure, Likely, Hunch', self.problems(c))

    def test_copy_panel_needs_its_app_name(self):
        c = sample()
        c["skills"]["look"][0]["next"].pop("app_name")
        self.assertIn("skills.look[0].next.app_name: needs text", self.problems(c))

    def test_rule_table_needs_one_value_per_app(self):
        c = sample()
        c["recommendations"]["cards"][0]["rule_comparison"]["rows"][0]["has"].pop()
        self.assertIn("has 4 values for 5 apps", self.problems(c))

    def test_sparse_overview_needs_sparse_findings(self):
        c = sample()
        c["overview"]["state"] = "sparse"
        self.assertIn('set "sparse" together with recommendations.state "sparse"', self.problems(c))

    def test_sampled_is_claude_ai_only(self):
        c = sample()
        c["overview"]["state"] = "sampled"
        self.assertIn('"sampled" is only for a claude.ai review', self.problems(c))

    def test_sampled_review_names_two_explore_rows(self):
        c = claude_ai(sample())
        del c["overview"]["explore"]["skills"]
        self.assertIn("overview.explore.skills: needs text", self.problems(c))
        c = claude_ai(sample())
        c["overview"]["explore"]["habits"] = "How you use claude.ai."
        self.assertIn("overview.explore.habits: isn't used on a sampled review", self.problems(c))

    def test_evidence_takes_one_or_two_quotes(self):
        c = sample()
        c["recommendations"]["cards"][1]["evidence"]["quote"] = ["still not working", "还是不行"]
        self.assertEqual(report_content.validate(c), [])
        c["recommendations"]["cards"][1]["evidence"]["quote"] = ["one", "two", "three"]
        self.assertIn("recommendations.cards[1].evidence.quote: holds 3 quotes", self.problems(c))

    def test_first_review_has_no_follow_up(self):
        c = sample()
        c["review"]["first_review"] = True
        self.assertIn("overview.follow_up: should be null on a first review", self.problems(c))
        self.assertEqual(self.problems(first_review(sample())), "")

    def test_follow_up_review_needs_its_follow_up(self):
        c = sample()
        c["overview"]["follow_up"] = None
        self.assertIn("overview.follow_up: is empty on a follow-up review", self.problems(c))

    def test_no_findings_state_has_no_cards(self):
        c = sample()
        c["recommendations"]["state"] = "none"
        self.assertIn('recommendations.cards: should be empty in the "none" state', self.problems(c))

    def test_more_to_act_on_only_with_one_or_two_cards(self):
        c = sample()
        c["recommendations"]["more_to_act_on"] = ["fix_first"]
        self.assertIn("shows only on a page with one or two cards", self.problems(c))

    def test_card_ids_must_match_kept_candidates(self):
        c = sample()
        next(k for k in c["recommendations"]["cards"] if k["id"] == "p-retry")["id"] = "p-other"
        found = self.problems(c, CANDIDATES)
        self.assertIn("p-other has no kept candidate", found)
        self.assertIn("has no card p-retry, which kept candidate c6 points to", found)

    def test_fix_rows_must_match_the_candidate_record(self):
        c = sample()
        c["skills"]["fix"].pop()  # mermaid-diagrams
        self.assertIn("skills.fix lists mermaid-diagrams, which no row names", self.problems(c, CANDIDATES))

    def test_look_rows_must_match_the_candidate_record(self):
        c = sample()
        c["skills"]["look"][1]["skills"] = ["commit-message"]  # drops pdf-tools
        self.assertIn("skills.look lists pdf-tools, which no row names", self.problems(c, CANDIDATES))

    def test_fix_held_by_a_card_matches_fixed_by_card(self):
        c = sample()
        c["skills"]["fix"][0]["fix"] = {"card": "p-rules", "line": "[Recommendation 1](#p-rules) fixes this."}
        self.assertIn("differ from the candidate record's skills.fixed_by_card", self.problems(c, CANDIDATES))
        record = copy.deepcopy(CANDIDATES)
        record["skills"]["fixed_by_card"] = {"release-notes": "p-rules"}
        self.assertEqual(self.problems(c, record), "")

    def test_limit_recs_point_to_cards(self):
        c = sample()
        c["habits"]["limit_recs"]["codex"].append(["p-gone", "nothing"])
        self.assertIn("habits.limit_recs.codex[1]: p-gone isn't a card in this report", self.problems(c))

    def test_milestone_week_and_label(self):
        c = sample()
        c["habits"]["milestones"][0] = {"week": "2026-04-15", "label": "A label much longer than twenty-five"}
        found = self.problems(c)
        self.assertIn("habits.milestones[0].week: should be the Monday", found)
        self.assertIn("habits.milestones[0].label: is 36 characters", found)

    def test_local_review_leaves_out_what_the_script_reads(self):
        c = sample()
        c["habits"]["scope"] = []
        c["settings"]["schedule"] = None
        c["notes_for_next_review"] = "notes"
        found = self.problems(c)
        self.assertIn("habits.scope: is for claude.ai only", found)
        self.assertIn("settings.schedule: is for claude.ai only", found)
        self.assertIn("notes_for_next_review: is for claude.ai only", found)

    def test_claude_ai_needs_scope_notes_and_no_automation(self):
        c = claude_ai(sample())
        c["habits"].pop("scope")
        c.pop("notes_for_next_review")
        c["habits"]["automate"] = SAMPLE["habits"]["automate"]
        found = self.problems(c)
        self.assertIn("habits.scope: should be a list", found)
        self.assertIn("notes_for_next_review: needs text", found)
        self.assertIn("habits.automate: should be empty on claude.ai", found)

    def test_command_line_exit_codes(self):
        script = SKILL / "scripts/report_content.py"
        ok = subprocess.run([sys.executable, str(script), str(ROOT / "tests/fixtures/sample-report.content.json"),
                             "--candidates", str(ROOT / "tests/fixtures/sample-candidates.json")], capture_output=True, text=True)
        self.assertEqual((ok.returncode, ok.stdout.strip()), (0, "Content check passed."))
        bad = sample()
        bad["version"] = 2
        broken = Path(self._tmp()) / "content.json"
        broken.write_text(json.dumps(bad))
        run = subprocess.run([sys.executable, str(script), str(broken)], capture_output=True, text=True)
        self.assertEqual(run.returncode, 1)
        self.assertIn("version: should be 1", run.stdout)

    def _tmp(self):
        import tempfile
        d = tempfile.mkdtemp()
        self.addCleanup(lambda: __import__("shutil").rmtree(d, ignore_errors=True))
        return d


if __name__ == "__main__":
    unittest.main()
