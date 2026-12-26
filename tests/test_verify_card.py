"""The untested-changes card: SKILL.md and the sample report recommend one verify skill and a VERIFY.md per project."""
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
        steps = ["Look for checks I already have", "Draft VERIFY.md", "How to start it", "end to end", "What counts as a pass",
                 "What must never go out", "Draft the skill", "Run it once", "wait for my yes before you save any"]
        at = [prompt.find(s) for s in steps]
        self.assertNotIn(-1, at, dict(zip(steps, at)))
        self.assertEqual(at, sorted(at))
        self.assertIn("don't add a second one", prompt)

    def test_one_skill_serves_every_project_and_each_project_gets_its_own_file(self):
        prompt = flat(CARD["recommendation"]["prompt"])
        self.assertIn("a skill called verify in my home folder", prompt)
        self.assertIn("a VERIFY.md in Atlas", prompt)
        self.assertIn("It reads the project's VERIFY.md each time", prompt)
        # a home skill hides a project's own verify in Claude Code, and never reaches teammates or cloud sessions
        self.assertIn("If the project has its own verify skill, a home one can hide it", prompt)
        self.assertIn("Teammates and cloud sessions won't have the skill", prompt)
        # saved in the home folder, never in the project
        self.assertIn("~/.agents/skills/verify", prompt)
        self.assertNotRegex(prompt, r"(?<!~/)\.(agents|claude)/skills")

    def test_the_sample_prompt_works_from_the_report(self):
        rec = CARD["recommendation"]
        self.assertEqual(check_report.prompt_problems(rec["prompt"], "Codex"), [])
        self.assertLessEqual(len(rec["prompt"]), 1700, "leave room for a longer project name and more apps")
        self.assertIn("verify skill", rec["action"])
        page = (SKILL_DIR / "report-template.html").read_text()
        article = re.search(r'<article id="p-trust".*?</article>', page, re.S)[0]
        self.assertEqual(html.unescape(re.search(r"<pre>(.*?)</pre>", article, re.S)[1]), rec["prompt"])
        self.assertNotIn("ship-checks", page)

    def test_every_case_has_an_answer(self):
        text = flat(section())
        cases = {"**Which project.**": ["the one with the most of the cited sessions", "at least two", "recommend a saved rule instead"],
                 "**The skill is already there.**": ["never a second skill", '"Write a VERIFY.md for [project]"', "read VERIFY.md"],
                 "**The project has its own `verify` skill.**": ["personal skill wins", "one Claude Code wrote itself", "keep that skill"],
                 "**The project has another check.**": ["`existing_rule`", "`VERIFY.md` names it"],
                 "**Nothing to run.**": ["documents or data", "checks the files themselves"],
                 "**claude.ai.**": ["tool calls aren't measured", "recommends asking better questions"],
                 "**Teammates and cloud sessions.**": ["don't get a home-folder skill", "instruction file"],
                 "**Where it's saved.**": ["`~/.claude/skills/verify/`", "`~/.agents/skills/verify/`", "`~/.gemini/config/skills/verify/`", "docs name", "keeps one copy"]}
        starts = [text.find(case) for case in cases] + [text.find("The prompt, under 1,800")]
        self.assertNotIn(-1, starts)
        for (case, said), start, end in zip(cases.items(), starts, starts[1:]):
            for words in said:
                self.assertIn(words, text[start:end], case)

    def test_a_skill_that_was_there_and_never_ran_gets_a_reason_and_is_shown_before_it_changes(self):
        # a real review wrote "your verify skill exists and was never run", then only asked for a VERIFY.md, and
        # its last step showed that file alone though step 3 could change a skill every project uses
        case = re.search(r"\*\*The skill is already there\.\*\*(.*?)\*\*The project has its own", flat(section()))[1]
        for words in ("look in the cited sessions first", "Find out why my [skill's name] skill didn't run before those changes went out",
                      "If it's newer than they are, there's nothing to fix", "link the copy I have", "If its description doesn't say",
                      "line to the project's instruction file that says to run it first", "If the skill doesn't read VERIFY.md, add that to the draft",
                      "When the skill did run there", "Keep step 5 word for word", "changes in every project"):
            self.assertIn(words, case)

    def test_habits_gives_the_same_advice(self):
        page = (SKILL_DIR / "report-template.html").read_text()
        self.assertNotIn("A saved rule to test before shipping", page)
        self.assertIn("A skill or rule that tests before shipping brings it down.", page)

    def test_claude_ai_is_left_off_a_card_about_checks_the_ai_ran(self):
        # tool calls aren't measured there, so its chats can't show the habit
        self.assertEqual(CARD["apps"], ["Claude Code", "Codex"])


if __name__ == "__main__":
    unittest.main()
