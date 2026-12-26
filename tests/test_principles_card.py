"""Several different corrections in one project that share one idea get one principles file. Synthetic data only."""
import copy
import html
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent / "plugins/second-look/skills/second-look"
SCRIPTS = SKILL_DIR / "scripts"
SKILL = (SKILL_DIR / "SKILL.md").read_text()
sys.path.insert(0, str(SCRIPTS))
import check_report as check  # noqa: E402

A, B, C, OTHER = "claude_code:0000000a", "claude_code:0000000b", "codex:0000000c", "codex:0000000d"
ROWS = [
    {"what": "fewer colors", "quote": "too many colors, one is enough", "evidence": [A]},
    {"what": "no borders", "quote": "drop the borders, the spacing already does it", "evidence": [A]},
    {"what": "one button per screen", "quote": "one button per screen", "evidence": [B]},
]


def skill_prompt():
    """The prompt SKILL.md gives, as the reader would copy it, with its [slots] still in place."""
    part = SKILL.split("**The principles card.**", 1)[1].split("When you already know the file", 1)[0]
    return "\n".join(line[1:].strip() for line in part.splitlines() if line.startswith(">"))


def fill(file, quotes):
    prompt = skill_prompt().replace('- "[quote]" ([date])', quotes)
    for slot, said in {"design": "design", "project": "atlas", "3": "3", "the sentence": "Keep each screen calm",
                       "docs/DESIGN.md": file, "CLAUDE.md": "CLAUDE.md"}.items():
        prompt = prompt.replace(f"[{slot}]", said)
    return prompt


class PrinciplesCardTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.run_file = Path(folder.name) / "window.json"
        sample = lambda i: {"id": i, "flagged": True, "text": "…"}
        self.run_file.write_text(json.dumps({"projects": {"project-1a": "atlas", "project-2b": "beacon"}, "corrections": {"by_project": [
            {"project": "project-1a", "samples": [sample(A), sample(B), sample(C)]},
            {"project": "project-2b", "samples": [sample(OTHER)]}]}}))

    def problems(self, rows=ROWS, file="docs/DESIGN.md", listed=True, action="Ask Claude Code to draft a short design principles file.",
                 edit=lambda p: p, **change):
        rows = copy.deepcopy(rows)
        prompt = edit(fill(file, "\n".join(f'- "{r["quote"]}" (Nov 18)' for r in rows)))
        page = f'<article id="p-design" class="icard"><h4>{action}</h4><pre>{html.escape(prompt)}</pre></article>'
        candidate = {"id": "c1", "area": "corrections", "decision": "kept", "card": "p-design",
                     "evidence": sorted({e for r in rows for e in r["evidence"]})}
        if listed:
            candidate["principles"] = {"project": "atlas", "kind": "design", "principle": "A calm screen", "file": file, "corrections": rows}
        candidate.update(change)
        return check.principles_problems(page, {"candidates": [candidate]}, [self.run_file])

    def one(self, found, words):
        self.assertEqual(len(found), 1, found)
        self.assertIn(words, found[0])

    def test_three_different_corrections_across_two_sessions_make_one_file(self):
        self.assertEqual(self.problems(), [])

    def test_the_skill_prompt_fills_and_passes_the_prompt_checks(self):
        prompt = fill("docs/DESIGN.md", "\n".join(f'- "{r["quote"]}" (Nov 18)' for r in ROWS))
        self.assertNotRegex(prompt, r"\[[^\]]+\]", "an unfilled slot")
        self.assertEqual(check.prompt_problems(prompt, "Claude Code"), [])
        self.assertLessEqual(len(prompt), 1500, "leave room for more corrections and longer quotes")

    def test_the_skill_says_what_counts(self):
        rule = " ".join(re.search(r"\n6\. \*\*One principles file\.\*\*(.*?)\nThe card follows", SKILL, re.S)[1].split())
        for words in (f"At least {check.PRINCIPLES_MIN} different corrections, across at least {check.PRINCIPLES_SESSIONS_MIN} sessions",
                      "The same correction again counts once", "Leave out bugs, project facts, wrong commands, misread requests, changes of mind",
                      "Never add up corrections from different projects", "leave out claude.ai, ChatGPT and Gemini chats", "record it as dropped with its count"):
            self.assertIn(words, rule)
        self.assertIn("read only the words they typed", SKILL)

    def test_a_file_that_already_says_it_is_sharpened_without_a_list(self):
        rule = {"file": "docs/DESIGN.md", "rule": "Keep each screen calm"}
        self.assertEqual(self.problems(listed=False, existing_rule=rule), [])

    def test_two_corrections_or_one_session_are_too_few(self):
        self.one(self.problems(ROWS[1:]), "2 different corrections across 2 sessions")
        self.one(self.problems([{**r, "evidence": [A]} for r in ROWS]), "3 different corrections across 1 session;")

    def test_the_same_correction_again_is_one_correction(self):
        again = [{**ROWS[0], "evidence": [i]} for i in (A, B, C)]
        found = self.problems(again)
        self.assertTrue(any("listed twice" in p for p in found), found)
        self.assertTrue(any("1 different correction across 3 sessions" in p for p in found), found)

    def test_corrections_from_another_project_dont_count(self):
        self.one(self.problems(ROWS[:2] + [{**ROWS[2], "evidence": [OTHER]}]), f"{OTHER} is from beacon")

    def test_the_record_may_give_the_collectors_project_id_but_the_card_gives_the_name(self):
        group = {"project": "project-1a", "kind": "design", "principle": "Calm", "file": "docs/DESIGN.md", "corrections": ROWS}
        self.assertEqual(self.problems(principles=group), [])
        self.one(self.problems(principles=group, edit=lambda p: p.replace("atlas", "project-1a")), "write the project's name, atlas")
        self.one(self.problems(principles={**group, "project": "project-2b"}, listed=False)[:1], "is from atlas")

    def test_a_file_that_exists_is_extended(self):
        self.assertEqual(self.problems(file="design/principles.md", action="Ask Claude Code to add these to your design principles."), [])
        self.one(self.problems(edit=lambda p: p.replace("add to it and don't start a second one", "use it")), "don't start a second")
        self.one(self.problems(edit=lambda p: p.replace(", so it doesn't load in every session", "")), "load in every session")

    def test_the_prompt_for_a_file_they_have_passes_without_the_new_file_words(self):
        # what a model wrote for one on 2026-12-25: the instruction file already points to it, so there is no line to add
        known = lambda p: ("Add to the design principles in docs/look.md in my atlas project.\n" + "\n".join(f'- "{r["quote"]}"' for r in ROWS) +
                           "\n1. Read docs/look.md. Add to it and don't start a second file.\n2. Use my words, and add nothing I didn't say.\n"
                           "3. Keep the line in CLAUDE.md that points to it.\n4. Show me the edits in full and wait for my yes before you save.")
        self.assertEqual(self.problems(file="docs/look.md", edit=known), [])

    def test_a_card_cant_ask_for_the_file_without_the_corrections_behind_it(self):
        self.one(self.problems(listed=False), "asks for a principles file")

    def test_the_prompt_keeps_their_words_and_waits(self):
        self.one(self.problems(edit=lambda p: p.replace("one is enough", "use fewer")), "too many colors, one is enough")
        self.one(self.problems(edit=lambda p: p.replace(" and wait for my yes", "")), "wait for my yes")

    def test_curly_quotes_and_chinese_words_match(self):
        rows = ROWS[:2] + [{"what": "one button", "quote": "一个页面只留一个按钮", "evidence": [B]}]
        self.assertEqual(self.problems(rows, edit=lambda p: p.replace("didn't", "didn’t").replace('"', "”")), [])

    def test_evidence_is_the_corrections_own_sessions(self):
        self.one(self.problems(evidence=[A, B, C]), "no more and no fewer")

    def test_chats_have_no_folder(self):
        for app in ("claude_ai", "chatgpt", "gemini_web"):
            self.one(self.problems(ROWS[:2] + [{**ROWS[2], "evidence": [f"{app}:0000000b"]}]), "no project folder")

    def test_principles_never_go_in_a_file_with_another_job(self):
        for file in ("SECURITY.md", "docs/SECURITY.md", "CLAUDE.md", "AGENTS.md"):
            self.one(self.problems(file=file), "a file of their own")

    def test_one_file_gets_one_card(self):
        quotes = "\n".join(f'- "{r["quote"]}"' for r in ROWS)
        group = {"project": "atlas", "kind": "design", "principle": "Calm", "file": "docs/DESIGN.md", "corrections": ROWS}
        cards = [{"area": "corrections", "decision": "kept", "card": c, "evidence": [A, B], "principles": group} for c in ("p-a", "p-b")]
        page = "".join(f'<article id="{c}" class="icard"><pre>{html.escape(fill("docs/DESIGN.md", quotes))}</pre></article>' for c in ("p-a", "p-b"))
        self.one(check.principles_problems(page, {"candidates": cards}), "p-b: another card already asks for docs/DESIGN.md")

    def test_a_malformed_record_is_reported_and_never_crashes(self):
        self.one(self.problems(evidence=[{}]), "no more and no fewer")
        self.problems(card=["x"])
        for broken in ([], {}, {"corrections": [None]}, {"project": "atlas", "kind": ["design"], "principle": "x", "file": "y", "corrections": ROWS}):
            self.one(self.problems(principles=broken), "needs principles as")


if __name__ == "__main__":
    unittest.main()
