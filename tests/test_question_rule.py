"""The Over-trust card when the person's own questions are the weak side: one rule that has the AI question important work."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = ROOT / "plugins/second-look/skills/second-look"
sys.path.insert(0, str(SKILL_DIR / "scripts"))
import check_report  # noqa: E402

SKILL = (SKILL_DIR / "SKILL.md").read_text()
SLOTS = {"apps": "Codex and Claude Code", "work": "a change to the Atlas beta",
         "what they rarely asked, with its count and dates":
         "that 9 of my 66 build and research sessions asked for sources, what could break or a critique, Nov 2–29"}


def section():
    found = re.search(r"\n\*\*The question rule\.\*\*(.*?)\n\*\*The principles card", SKILL, re.S)
    return found[1] if found else ""


def filled(text):
    for slot, said in SLOTS.items():
        text = text.replace(f"[{slot}]", said)
    return text


def prompt():
    return filled("\n".join(line.strip()[1:].strip() for line in section().splitlines() if line.strip().startswith(">")))


class QuestionRuleTests(unittest.TestCase):
    def test_the_prompt_fills_and_passes_the_prompt_checks(self):
        self.assertTrue(prompt(), "SKILL.md gives no prompt for the question rule")
        self.assertNotRegex(prompt(), r"\[[^\]]+\]", "an unfilled slot")
        self.assertEqual(check_report.prompt_problems(prompt(), "Codex"), [])

    def test_a_fresh_agent_challenges_and_the_three_questions_follow(self):
        steps = ["start a fresh helper agent", "never your reasoning", "challenge the result", "hardest to undo",
                 "what wasn't checked", "which decisions you made for me", "Skip this for small changes",
                 "don't add a second", "wait for my yes before you save"]
        at = [prompt().find(s) for s in steps]
        self.assertNotIn(-1, at, dict(zip(steps, at)))
        self.assertEqual(at, sorted(at))

    def test_the_claude_ai_prompt_asks_only_for_what_a_chat_can_do(self):
        text = " ".join(section().split())
        chat = filled(re.search(r'so the prompt is: (Remember this: ".*?")', text)[1])
        self.assertEqual(check_report.prompt_problems(chat, "claude.ai"), [])
        self.assertNotIn("helper agent", chat)
        self.assertIn("challenge the result", chat)

    def test_the_action_says_challenge_and_never_blames(self):
        text = " ".join(section().split())
        self.assertIn("has a second AI challenge [work], so you don't have to take the first one's word for it", text)
        self.assertIn("Never say they trust the AI blindly", text)
        self.assertNotRegex(text, r"prove .{0,20}wrong")

    def test_it_stays_on_important_work_and_is_judged_by_its_answers(self):
        text = " ".join(section().split())
        for words in ('Never "everything"', '"Fewer surprises after launch"', "It leaves out the extra usage", "which claim would matter most if it's wrong",
                      "Output checking can stay low when the rule works"):
            self.assertIn(words, text)

    def test_a_rule_that_works_is_not_reported_as_one_that_failed(self):
        trust = " ".join(re.search(r"- \*\*Over-trust\.\*\*(.*?)\n- \*\*", SKILL, re.S)[1].split())
        self.assertIn("the cited sessions show its answers, it works: drop the card with `rule_already_saved`", trust)
        self.assertIn('goes under "Keep doing these"', " ".join(section().split()))

    def test_the_preview_uses_the_prompt_the_skill_gives(self):
        preview = (ROOT / "tests/report-scenarios.mjs").read_text()
        for line in prompt().split("\n"):
            # the first line's count is worded per report
            if line and not line.startswith("Save a rule"):
                self.assertIn(line, preview)


if __name__ == "__main__":
    unittest.main()
