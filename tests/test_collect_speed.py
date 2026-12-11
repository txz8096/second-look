"""Synthetic data only: the collector stays fast on a large history, and the faster paths return what the slow ones did."""
import datetime as dt
import json
import random
import subprocess
import sys
import tempfile
import time
import tracemalloc
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
import fake_histories as fake
from test_report_data import SCRIPTS, collect

RULE = "Remember to run the linter and the unit tests before you commit anything."
REPEATS = 15000
PASTE = "QUJD" * REPEATS   # an unbroken paste, such as a base64 blob or a minified file: 60,000 characters with no space


def paste(i):
    """An unbroken paste that is different for every i from 0 to 3."""
    return ("QUJ" + "ABCD"[i]) * REPEATS


def word(i):
    """A made-up word that is different for every i."""
    letters = ""
    while True:
        letters += "abcdefghij"[i % 10]
        i //= 10
        if not i:
            return "w" + letters


class RedactionTests(unittest.TestCase):
    def test_redaction_removes_what_the_pattern_matches(self):
        cases = {
            "mail pat@example.com today": "mail # today",
            "key sk-abcdefghijkl ok": "key # ok",
            "my token = abc123 and API_KEY: xyz": "my # and #",
            # a match that ends inside a run of address characters: the rest of the run is still an address
            "sk-abcdefghijkl.foo@bar.com": "##",
            "a@b.com.AU": "#.AU",
            "x.pat@example.com": "#",
            "no secret here": "no secret here",
            "": "",
        }
        for text, expected in cases.items():
            self.assertEqual(collect.redact(text, "#"), expected, text)
            self.assertEqual(collect.redact(text, "#"), collect.SECRET.sub("#", text), text)

    def test_redaction_matches_the_pattern_on_random_text(self):
        rng = random.Random(7)
        parts = ["sk-", "sk-abcdefghijkl", "a", "B", "9", ".", "-", "_", "%", "+", "@", " ", "\n", ":", "=", "token",
                 "API_KEY", "password", "api-key", ".com", ".io", "x@y.co", "/", "é"]
        for _ in range(20000):
            text = "".join(rng.choice(parts) for _ in range(rng.randint(0, 14)))
            self.assertEqual(collect.redact(text, "[redacted]"), collect.SECRET.sub("[redacted]", text), repr(text))

    def test_web_addresses_are_dropped_as_before(self):
        slow = collect.re.compile(r"\S+://\S+")   # the pattern before it was anchored to the start of a run
        rng = random.Random(3)
        parts = ["a", "b", "/", ":", "://", "//", " ", "\n", "\t", "http", "x.co", ":/", "é", "\u00a0", "\u2003"]
        for _ in range(20000):
            text = "".join(rng.choice(parts) for _ in range(rng.randint(0, 12)))
            self.assertEqual(collect.URL.sub(" ", text), slow.sub(" ", text), repr(text))

    def test_a_long_unbroken_paste_is_cleaned_in_time_that_grows_with_its_length(self):
        # processor time, so a busy machine doesn't fail it. Trying an address at every character took seven seconds for the first call alone
        start = time.process_time()
        sample = collect.clean("Use this file: " + PASTE + " and write to pat@example.com", 40)
        phrases = collect.repeated_phrases([(None, "s1", PASTE + " " + RULE)])
        words = collect.request_words(PASTE + " see https://example.com/budget/onboarding for the onboarding steps")
        self.assertLess(time.process_time() - start, 2)
        self.assertEqual(words, {"onboarding", "steps", PASTE.lower()})
        self.assertEqual(sample, ("Use this file: " + PASTE)[:40])
        self.assertEqual(phrases, [])


class RepeatedPhraseTests(unittest.TestCase):
    def test_counts_the_sessions_a_phrase_recurs_in(self):
        prompts = [(None, f"s{i}", f"Screen {i}. {RULE}") for i in range(4)]
        prompts += [(None, "s0", RULE)]   # said twice in one session: still one session
        prompts += [(None, f"t{i}", "Always answer in short plain sentences with no jargon please.") for i in range(3)]
        prompts += [(None, f"u{i}", "Keep the old navigation labels exactly as they are today.") for i in range(2)]   # two sessions: under the line
        prompts += [(None, f"v{i}", "Send the weekly numbers to pat@example.com before noon on Friday") for i in range(3)]
        # overlapping windows of one sentence come back joined, with the sessions that typed it
        self.assertEqual(collect.repeated_phrases(prompts), [
            {"phrase": "screen remember to run the linter and the unit tests before you commit anything", "sessions": 4,
             "ids": ["s3", "s2", "s1"]},
            {"phrase": "always answer in short plain sentences with no jargon please", "sessions": 3, "ids": ["t2", "t1", "t0"]},
            {"phrase": "send the weekly numbers to before noon on friday", "sessions": 3, "ids": ["v2", "v1", "v0"]},
        ])

    def test_phrases_said_in_one_session_are_not_all_held_in_memory(self):
        # 150 sessions of 2,000 words nobody repeats, and one rule three sessions share
        prompts = [(None, f"s{s}", " ".join(word(s * 2000 + i) for i in range(2000)) + (" " + RULE if s < 3 else ""))
                   for s in range(150)]
        tracemalloc.start()
        phrases = collect.repeated_phrases(prompts)
        peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        self.assertEqual(phrases[0], {"phrase": "remember to run the linter and the unit tests before you commit anything",
                                      "sessions": 3, "ids": ["s2", "s1", "s0"]})
        # the counting table is 16 MB; holding every phrase with its sessions took over 150 MB
        self.assertLess(peak, 48 * 1024 * 1024)


class FewerLinesParsedTests(unittest.TestCase):
    def test_usage_and_starting_context_parse_only_the_lines_they_read(self):
        at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=2)
        stamp = fake.iso(at)
        usage = {"input_tokens": 1000, "cache_read_input_tokens": 30000, "cache_creation_input_tokens": 500, "output_tokens": 200}
        rows = [
            {"type": "user", "timestamp": stamp, "message": {"role": "user", "content": "<command-name>/tidy</command-name>"}},
            {"type": "attachment", "timestamp": stamp, "attachment": {"type": "skill_listing", "content": "- tidy: Tidy a folder\n- sweep: Sweep a folder"}},
            {"type": "assistant", "timestamp": stamp, "message": {"id": "m1", "model": "claude-opus-5-5", "usage": usage, "content": [
                {"type": "tool_use", "name": "Skill", "input": {"skill": "sweep"}}]}},
        ]
        # what fills a real log: tool results, which neither pass reads
        rows += [{"type": "user", "timestamp": stamp, "message": {"role": "user", "content": [
            {"type": "tool_result", "content": f"line {i} of the file"}]}} for i in range(500)]
        with tempfile.TemporaryDirectory() as home:
            fake.jsonl(Path(home) / ".claude/projects/budget/s1.jsonl", rows)
            with mock.patch.object(collect.json, "loads", wraps=json.loads) as loads:
                metered = collect.usage_by_session(home, at - dt.timedelta(days=1))
                start = collect.starting_context(home, metered)
        self.assertLess(loads.call_count, 10)   # 1,006 before: both passes parsed every line
        ctx, weighted = collect.claude_usage(usage)
        self.assertEqual(metered, {("claude_code", "s1"): {"usage": weighted, "reread": 0, "turns": 1, "peak": 31500,
                                                           "start_tokens": 31500, "model": "claude-opus-5-5",
                                                           "lookup_carry": 0, "lookup_carry_long": 0}})
        self.assertEqual(ctx, 31500)
        self.assertEqual({k: start[k] for k in ("typical_tokens", "skills_listed", "skills_run", "unused_skills")},
                         {"typical_tokens": 31500, "skills_listed": 2, "skills_run": 2, "unused_skills": []})


class CollectorNumbersTests(unittest.TestCase):
    """The whole collector on one small history, with the numbers the report reads spelled out."""

    def test_a_history_with_long_pastes_and_secrets_gives_these_numbers(self):
        at = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=3)
        with tempfile.TemporaryDirectory() as home:
            for i in range(4):
                when = at + dt.timedelta(hours=i)
                fake.claude_code_log(home, f"tidy-{i}", [
                    (when, f"Tidy the changelog for release {i}. {RULE}"),
                    (when + dt.timedelta(minutes=5), f"No, that's wrong. My token = abc123 so mail pat@example.com with {paste(i)}"),
                ])
            fake.codex_session(Path(home) / ".codex/sessions/2026/12/01", "paste",
                               [(at, f"Tidy the changelog for the beta. {RULE} {PASTE}")])
            run = subprocess.run([sys.executable, str(SCRIPTS / "collect.py"), "--days", "30", "--home", home],
                                 capture_output=True, text=True, check=True)
        got = json.loads(run.stdout)
        claude, codex = got["tools"]["claude_code"], got["tools"]["codex"]
        self.assertEqual({k: claude[k] for k in ("sessions", "prompts", "correction_count", "one_turn_sessions")},
                         {"sessions": 4, "prompts": 8, "correction_count": 4, "one_turn_sessions": 0})
        self.assertEqual({k: codex[k] for k in ("sessions", "prompts", "correction_count", "one_turn_sessions")},
                         {"sessions": 1, "prompts": 1, "correction_count": 0, "one_turn_sessions": 1})
        cleaned = [("No, that's wrong. My [redacted] so mail [redacted] with " + paste(i))[:200] for i in range(4)]
        self.assertEqual(sorted(claude["correction_samples"]), cleaned)
        self.assertEqual(sorted(claude["opening_prompt_samples"]), [f"Tidy the changelog for release {i}. {RULE}" for i in range(4)])
        self.assertEqual(codex["opening_prompt_samples"], [(f"Tidy the changelog for the beta. {RULE} " + PASTE)[:300]])
        newest = [collect.evidence_id({"source": "claude_code", "session": f"tidy-{i}"}) for i in (3, 2, 1)]
        self.assertEqual(got["repeated_instructions"], [
            {"phrase": "remember to run the linter and the unit tests before you commit anything", "sessions": 5, "ids": newest},
            {"phrase": "no that's wrong my so mail with", "sessions": 4, "ids": newest},
        ])
        corrections = got["corrections"]
        self.assertEqual({k: corrections[k] for k in ("sessions", "followups", "flagged")}, {"sessions": 5, "followups": 4, "flagged": 4})
        self.assertEqual(sorted(s["text"] for s in corrections["by_project"][0]["samples"]), cleaned)


if __name__ == "__main__":
    unittest.main()
