"""The untested-changes card: SKILL.md and the sample report recommend the same project verify skill."""
import html
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = ROOT / "plugins/second-look/skills/second-look"
sys.path.insert(0, str(SKILL_DIR / "scripts"))
import check_report  # noqa: E402

SKILL = (SKILL_DIR / "SKILL.md").read_text()
CONTENT = json.loads((ROOT / "tests/fixtures/sample-report.content.json").read_text())
CARD = next(c for c in CONTENT["recommendations"]["cards"] if c["id"] == "p-trust")


def flat(text):
    return " ".join(text.replace("’", "'").replace("“", '"').replace("”", '"').split())


def section():
    """The verify skill's part of "Choose the cards before you write them"."""
    found = re.search(r"\n- \*\*The verify skill\.\*\*(.*?)\n- \*\*", SKILL, re.S)
    return found[1] if found else ""


def prompt_shape():
    """The prompt SKILL.md gives, as the reader would copy it, with its [slots] still in place."""
    return "\n".join(line.strip()[1:].strip() for line in section().splitlines() if line.strip().startswith(">"))


class VerifyCardTests(unittest.TestCase):
    def test_the_ai_side_gets_a_verify_skill_and_the_persons_side_keeps_better_questions(self):
        trust = flat(re.search(r"- \*\*Over-trust\.\*\*(.*?)\n- \*\*", SKILL, re.S)[1])
        self.assertIn("`verify` skill", trust)
        self.assertIn("asking better questions", trust)
        self.assertNotIn("or a saved rule that runs the check before anything ships", trust)

    def test_the_sample_prompt_is_the_prompt_the_skill_gives(self):
        self.assertTrue(prompt_shape(), "SKILL.md gives no prompt for the verify skill")
        prompt = flat(CARD["recommendation"]["prompt"])
        at = 0
        for fixed in re.split(r"\[[^\]]*\]", flat(prompt_shape())):
            fixed = fixed.strip()
            if fixed:
                self.assertIn(fixed, prompt[at:])
                at = prompt.index(fixed, at) + len(fixed)

    def test_the_prompt_finds_writes_runs_shows_and_waits(self):
        prompt = flat(CARD["recommendation"]["prompt"])
        steps = ["already checks", "How to start it", "end to end", "What counts as a pass", "Run it once", "wait for my yes"]
        at = [prompt.find(s) for s in steps]
        self.assertNotIn(-1, at, dict(zip(steps, at)))
        self.assertEqual(at, sorted(at))
        self.assertIn("don't add a second one", prompt)

    def test_the_sample_prompt_works_from_the_report(self):
        rec = CARD["recommendation"]
        self.assertEqual(check_report.prompt_problems(rec["prompt"], "Codex"), [])
        self.assertIn("verify skill", rec["action"])
        page = (SKILL_DIR / "report-template.html").read_text()
        article = re.search(r'<article id="p-trust".*?</article>', page, re.S)[0]
        self.assertEqual(html.unescape(re.search(r"<pre>(.*?)</pre>", article, re.S)[1]), rec["prompt"])
        self.assertNotIn("ship-checks", page)

    def test_every_case_has_an_answer(self):
        text = flat(section())
        cases = {"**Which project.**": ["the one with the most of the cited sessions", "at least two", "recommend a saved rule instead"],
                 "**A check already exists.**": ["it never adds a second check", '"Improve [its name] in [project]"', "in the home folder: improve that one",
                                                "`existing_rule`", "covers one part"],
                 "**Nothing to run.**": ["documents or data", "checks the files themselves"],
                 "**claude.ai.**": ["tool calls aren't measured", "recommends asking better questions"],
                 "**Where it's saved.**": ["`.claude/skills/verify/`", "`.agents/skills/verify/`", "docs name", "keeps one copy"]}
        starts = [text.find(case) for case in cases] + [text.find("The prompt, under 1,800")]
        self.assertNotIn(-1, starts)
        for (case, said), start, end in zip(cases.items(), starts, starts[1:]):
            for words in said:
                self.assertIn(words, text[start:end], case)

    def test_habits_gives_the_same_advice(self):
        page = (SKILL_DIR / "report-template.html").read_text()
        self.assertNotIn("A saved rule to test before shipping", page)
        self.assertIn("A skill or rule that tests before shipping brings it down.", page)

    def test_claude_ai_is_left_off_a_card_about_checks_the_ai_ran(self):
        # tool calls aren't measured there, so its chats can't show the habit
        self.assertEqual(CARD["apps"], ["Claude Code", "Codex"])


if __name__ == "__main__":
    unittest.main()
