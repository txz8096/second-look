"""The collector points the review at sessions it would otherwise find only by reading samples:
the same rules typed at the end of different requests, and a weekly request asked in new words each time."""
import datetime as dt
import hashlib
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "plugins/second-look/skills/second-look/scripts"))
import collect  # noqa: E402

NOW = dt.datetime.now(dt.timezone.utc)
RULES = "Answer in plain words and skip the summary. Put every estimate in a table. Link each claim to its page."
REQUESTS = ["Plan the onboarding emails for new testers, three of them.",
            "Compare two ways to store receipts on the phone.",
            "Outline the talk for the meetup in March.",
            "Draft questions for the interview with the accountant."]


def word(i, salt):
    """A made-up word of its own for each (i, salt)."""
    return "".join(chr(97 + b % 26) for b in hashlib.sha1(f"{i}-{salt}".encode()).digest()[:7])


def row(i, text, days_ago, project="docs"):
    start = (NOW - dt.timedelta(days=days_ago)).replace(hour=10)
    return {"source": "claude_code", "session": f"s{i}", "start": start, "first": text, "unattended": False,
            "skilled": False, "project": project, "category": "advice", "setups": [], "parallel": False, "repeat_of": 0}


class RepeatedRulesTests(unittest.TestCase):
    def test_rules_after_different_requests_are_one_phrase_with_its_sessions(self):
        prompts = [(None, f"claude_code:{i}", f"{req} {RULES}") for i, req in enumerate(REQUESTS)]
        [phrase] = collect.repeated_phrases(prompts)
        self.assertEqual(phrase["phrase"], "answer in plain words and skip the summary put every estimate in a table "
                                           "link each claim to its page")
        self.assertEqual(phrase["sessions"], 4)
        self.assertEqual(phrase["ids"], ["claude_code:3", "claude_code:2", "claude_code:1"])


class QuotedAgainTests(unittest.TestCase):
    def follow(self, i, *texts):
        return {**row(i, "Draft the help article on budgets.", 10 - i), "prompts": 1 + len(texts), "followups": [(t, False) for t in texts]}

    def test_a_phrase_quoted_in_three_sessions_is_listed_with_them(self):
        rows = [self.follow(0, "It's 'net worth' everywhere, like the app."),
                self.follow(1, "The app says \u201cnet worth\u201d. Same here."),
                self.follow(2, "\"Net worth\", please. The other words confuse people.", "Thanks, save it."),
                self.follow(3, "That's the wrong screen, I'm sure. Use 'balance' here.")]
        out = collect.corrections_summary(rows)
        self.assertEqual(out["quoted_again"], [
            {"phrase": "net worth", "sessions": 3, "ids": [collect.evidence_id(r) for r in rows[2::-1]]}])

    def test_apostrophes_and_two_sessions_are_not_enough(self):
        rows = [self.follow(i, "That's the wrong screen, I'm sure it's 'settings'.") for i in range(2)]
        rows += [self.follow(5 + i, "That's not it, I'm on the other one.") for i in range(3)]
        self.assertEqual(collect.corrections_summary(rows)["quoted_again"], [])


class WeeklyRhythmTests(unittest.TestCase):
    # the same check each Monday for four weeks, worded differently every time
    CHECK = ["Look through the recipe pages for photos that no longer show and list them.",
             "Which recipe pages have broken photos? Go through all of them and report.",
             "Scan the recipe section for missing images, page by page, please.",
             "Find recipe photos that fail to load again and group them by page."]
    # 40 other requests, each about its own thing, that all use the words "layout" and "because"
    OTHER = [f"Move the {word(i, 1)} {word(i, 2)} {word(i, 3)} into the layout because {word(i, 4)} said so" for i in range(40)]

    def rows(self, openers, weeks=(21, 14, 7, 0), first_day=0):
        monday = NOW.date() - dt.timedelta(days=NOW.date().weekday())
        out = []
        for i, (text, back) in enumerate(zip(openers, weeks)):
            day = dt.datetime.combine(monday - dt.timedelta(days=back - first_day), dt.time(10), dt.timezone.utc)
            out.append({**row(i, text, 0), "start": day})
        others = [row(100 + i, text, 1 + i) for i, text in enumerate(self.OTHER)]
        return out + others

    def summary(self, rows):
        return collect.automation_summary(rows, NOW - dt.timedelta(days=365))

    def test_a_weekly_request_in_new_words_is_listed_for_the_review(self):
        out = self.summary(self.rows(self.CHECK))
        self.assertEqual(out["repeats"], [])   # the definition of a repeat is unchanged
        [rhythm] = out["weekly_rhythm"]
        self.assertEqual((rhythm["weekday"], rhythm["weeks"]), ("Monday", 4))
        self.assertEqual([o["opener"] for o in rhythm["openers"]], self.CHECK)

    def test_a_skipped_week_breaks_the_rhythm(self):
        out = self.summary(self.rows(self.CHECK, weeks=(28, 14, 7, 0)))
        self.assertEqual(out["weekly_rhythm"], [])

    def test_a_word_most_openers_use_does_not_tie_them(self):
        # four Mondays of unrelated fixes share only words every request uses
        fixes = [f"Put the {word(i, 5)} {word(i, 6)} into the layout because {word(i, 7)} said so." for i in range(4)]
        out = self.summary(self.rows(fixes))
        self.assertEqual(out["repeats"], [])
        self.assertEqual(out["weekly_rhythm"], [])
        # the same four Mondays tied by a word only they use do make a rhythm
        tied = [f + " Pantry." for f in fixes]
        self.assertEqual([r["weeks"] for r in self.summary(self.rows(tied))["weekly_rhythm"]], [4])

    def test_a_request_worded_alike_each_week_stays_a_repeat_and_not_a_rhythm(self):
        same = ["Summarize the recipe comments from last week and list the open questions for the cooks."] * 5
        out = self.summary(self.rows(same, weeks=(28, 21, 14, 7, 0)))
        self.assertEqual([r["times"] for r in out["repeats"]], [5])
        self.assertEqual(out["weekly_rhythm"], [])


if __name__ == "__main__":
    unittest.main()
