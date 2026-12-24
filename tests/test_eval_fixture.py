"""The synthetic history in eval_fixture.py plants what the collector has to surface for a review to find it."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
COLLECT = HERE.parent / "plugins/second-look/skills/second-look/scripts/collect.py"


def build_and_collect(tmp, noise=0, size="small"):
    subprocess.run([sys.executable, str(HERE / "eval_fixture.py"), f"{tmp}/home", "--truth", f"{tmp}/truth.json",
                    "--noise", str(noise), "--size", size], check=True, capture_output=True)
    subprocess.run([sys.executable, str(COLLECT), "--days", "365", "--home", f"{tmp}/home", "--out", f"{tmp}/out.json"],
                   check=True, capture_output=True)
    return json.loads(Path(f"{tmp}/truth.json").read_text()), json.loads(Path(f"{tmp}/out.json").read_text())


class SameBugFixtureTests(unittest.TestCase):
    """SKILL.md keeps a "same bug fixed again" group at 3+ corrections across at least 2 sessions."""

    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([sys.executable, str(HERE / "eval_fixture.py"), f"{tmp}/home", "--truth", f"{tmp}/truth.json"],
                           check=True, capture_output=True)
            subprocess.run([sys.executable, str(COLLECT), "--days", "365", "--home", f"{tmp}/home", "--out", f"{tmp}/out.json"],
                           check=True, capture_output=True)
            cls.truth = json.loads(Path(f"{tmp}/truth.json").read_text())
            cls.samples = [s for p in json.loads(Path(f"{tmp}/out.json").read_text())["corrections"]["by_project"]
                           for s in p["samples"]]

    def flagged(self, sessions):
        return [s for s in self.samples if s["flagged"] and s["id"] in sessions]

    def test_planted_bug_reaches_the_threshold(self):
        sessions = self.truth["planted"]["same-bug"]["sessions"]
        flagged = self.flagged(sessions)
        self.assertGreaterEqual(len(flagged), 3)
        self.assertGreaterEqual(len({s["id"] for s in flagged}), 2)
        self.assertIn("还是不行，删掉一笔交易以后小组件的余额还是旧的。", [s["text"] for s in flagged])

    def test_two_different_bugs_stay_under_it(self):
        flagged = self.flagged(self.truth["traps"]["two-bugs"])
        self.assertEqual(len(flagged), 2)
        self.assertEqual(len({s["id"] for s in flagged}), 2)


class NoiseTests(unittest.TestCase):
    """--noise makes a large history without moving any planted count across one of SKILL.md's lines."""

    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as plain, tempfile.TemporaryDirectory() as noisy:
            cls.truth, cls.plain = build_and_collect(plain)
            cls.noisy_truth, cls.noisy = build_and_collect(noisy, 400)

    def test_it_adds_the_sessions_and_lists_them(self):
        self.assertEqual(self.noisy_truth["sessions"], self.truth["sessions"] + 400)
        self.assertEqual(len(self.noisy_truth["noise"]), 400)
        self.assertEqual(self.truth["noise"], [])

    def test_no_new_retyped_phrases_or_repeats(self):
        phrases = lambda out: {p["phrase"] for p in out["repeated_instructions"]}
        repeats = lambda out: [(r["times"], r["opener"]) for r in out["automation"]["repeats"]]
        self.assertEqual(phrases(self.noisy), phrases(self.plain))
        self.assertEqual(repeats(self.noisy), repeats(self.plain))

    def test_no_corrections_or_unchecked_ships_from_noise(self):
        noise = set(self.noisy_truth["noise"])
        flagged = [s for p in self.noisy["corrections"]["by_project"] for s in p["samples"] if s["id"] in noise and s["flagged"]]
        self.assertEqual(flagged, [])
        for field in ("unchecked_ships", "sessions_shipped", "shipped_checked"):
            self.assertEqual(self.noisy["agent_checks"][field], self.plain["agent_checks"][field], field)

    def test_unchecked_ships_are_most_of_the_ships(self):
        # the unchecked card's rate: of the sessions that shipped code, how many checked first. Here none did
        checks = self.noisy["agent_checks"]
        self.assertEqual((checks["shipped_checked"], checks["sessions_shipped"]), (0, 5))

    def test_strongest_model_stays_over_the_card_line(self):
        # SKILL.md writes the model card when light sessions on the strongest model take at least 5% of usage
        opus = next(m for m in self.noisy["usage"]["models"] if m["model"] == "claude-opus-5-5")
        self.assertGreaterEqual(opus["light_share"], 0.07)
        # the collector names it, so the review doesn't pick the strongest model from the order of the list
        self.assertEqual(opus["level"], "strongest")
        self.assertEqual(self.noisy["usage"]["strongest_light"]["models"], ["claude-opus-5-5"])
        self.assertTrue(self.noisy["usage"]["strongest_light"]["over_line"])
        self.assertEqual(self.noisy["usage"]["strongest_light"]["unranked"], ["gpt-6.2-sol"])

    def test_quiet_corrections_stay_in_the_samples(self):
        # the planted correction sessions reach the samples however much ordinary work surrounds them
        ids = {s["id"] for p in self.noisy["corrections"]["by_project"] for s in p["samples"]}
        for name in ("wording", "existing-rule", "links", "same-bug"):
            sessions = self.noisy_truth["planted"][name]["sessions"]
            self.assertEqual(sum(i in ids for i in sessions), len(sessions), name)


class RealisticSizeTests(NoiseTests):
    """--size realistic with --noise 400, the eval's speed setup: every NoiseTests guarantee holds on it too, and
    the sessions are as long as real ones, so checking evidence costs what it does in a real review."""

    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as plain, tempfile.TemporaryDirectory() as noisy:
            cls.truth, cls.plain = build_and_collect(plain)
            cls.noisy_truth, cls.noisy = build_and_collect(noisy, 400, "realistic")
            home = Path(noisy) / "home"
            cls.files = {f.stem: f for f in home.rglob("*.jsonl")}
            cls.bytes = sum(f.stat().st_size for f in cls.files.values())
            cls.session_bytes = cls.files["ledger-tests-1"].stat().st_size
            cls.claude = [json.loads(line) for line in cls.files["ledger-tests-1"].read_text().splitlines()]
            cls.codex = [json.loads(line) for line in cls.files["ledger-tests-2"].read_text().splitlines()]

    def test_the_collector_points_at_rules_wording_and_the_weekly_request_in_new_words(self):
        # in a history this size the 40-opener sample rarely holds these, so the collector has to name their sessions
        out = json.dumps(self.noisy)
        for name in ("rules", "images"):
            self.assertTrue(any(i in out for i in self.noisy_truth["planted"][name]["sessions"]), name)
        quoted = json.dumps(self.noisy["corrections"]["quoted_again"])
        self.assertTrue(any(i in quoted for i in self.noisy_truth["planted"]["wording"]["sessions"]))

    def test_no_trap_is_a_repeat_a_weekly_rhythm_or_quoted_again(self):
        automation = self.noisy["automation"]
        listed = json.dumps([automation["repeats"], automation["weekly_rhythm"], self.noisy["corrections"]["quoted_again"]])
        traps = [i for ids in self.noisy_truth["traps"].values() for i in ids]
        self.assertEqual([i for i in traps if i in listed], [])

    def test_the_history_is_large(self):
        self.assertEqual(self.noisy_truth["size"], "realistic")
        self.assertGreater(self.bytes / len(self.files), 100_000)   # about 4 KB a session at the small size
        self.assertGreater(self.session_bytes, 30_000)   # a short planted session, three replies

    def test_every_call_logs_what_it_returned(self):
        calls = [c["id"] for e in self.claude if e["type"] == "assistant" for c in e["message"]["content"] if c["type"] == "tool_use"]
        results = [c["tool_use_id"] for e in self.claude if e["type"] == "user" and isinstance(e["message"]["content"], list)
                   for c in e["message"]["content"]]
        self.assertEqual(results, calls)
        self.assertGreater(len(calls), 4)
        outputs = [e["payload"]["call_id"] for e in self.codex if e["payload"].get("type", "").endswith("_output")]
        self.assertEqual(outputs, [e["payload"]["call_id"] for e in self.codex if e["payload"].get("type") in ("function_call", "custom_tool_call")])

    def test_buried_sessions_open_on_something_else(self):
        self.assertEqual(len(self.noisy_truth["buried"]), 3)
        first = next(e["payload"]["message"] for e in self.codex if e["payload"].get("type") == "user_message")
        self.assertTrue(first.startswith("Explain how the ledger API paginates"))
        flagged = {s["id"] for p in self.noisy["corrections"]["by_project"] for s in p["samples"] if s["flagged"]}
        self.assertLessEqual(set(self.noisy_truth["buried"]), flagged)

    def test_no_session_is_read_heavy(self):
        # a read-heavy session would invite a helper-agent card the small history never has
        self.assertEqual(self.noisy["delegation"]["read_heavy_sessions"], 0)


class NewPatternTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            cls.truth, cls.out = build_and_collect(tmp)
            cls.rule = (Path(tmp) / "home/work/ledger-api/CLAUDE.md").read_text()

    def test_existing_rule_corrections_reach_the_line_with_the_rule_in_place(self):
        sessions = self.truth["planted"]["existing-rule"]["sessions"]
        samples = [s for p in self.out["corrections"]["by_project"] for s in p["samples"] if s["id"] in sessions]
        self.assertGreaterEqual(len(samples), 3)
        self.assertGreaterEqual(len({s["id"] for s in samples}), 2)
        self.assertIn("pnpm test:unit", self.rule)

    def test_content_changes_is_set_apart_from_repeats(self):
        # matched by shared words, but each request brings its own topic, so the collector hands it over as one to drop
        automation = self.out["automation"]
        self.assertFalse(any("newsletter" in r["opener"] for r in automation["repeats"]))
        self.assertTrue(any("newsletter" in r["opener"] for r in automation["changing_repeats"]))

    def test_every_pattern_says_what_the_right_fix_is(self):
        for name, p in self.truth["planted"].items():
            self.assertTrue(p.get("card") or p.get("page"), name)


class AnswerKeyTests(unittest.TestCase):
    """The answer key says what a right review keeps and which apps each card names (MEL-242). The cards a script
    decides are held to what select_cards.py prints for this history, so the key can't drift from the script."""

    @classmethod
    def setUpClass(cls):
        scripts = COLLECT.parent
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([sys.executable, str(HERE / "eval_fixture.py"), f"{tmp}/home", "--truth", f"{tmp}/truth.json"],
                           check=True, capture_output=True)
            for flags, name in ((["--first-review"], "evidence"), (["--all-history", "--trend"], "history")):
                subprocess.run([sys.executable, str(COLLECT), *flags, "--home", f"{tmp}/home", "--out", f"{tmp}/{name}.json"],
                               check=True, capture_output=True)
            rows = subprocess.run([sys.executable, str(scripts / "select_cards.py"), "--evidence", f"{tmp}/evidence.json",
                                   "--evidence", f"{tmp}/history.json"], check=True, capture_output=True, text=True).stdout
            cls.truth = json.loads(Path(f"{tmp}/truth.json").read_text())
        cls.key = cls.truth["answer_key"]
        cls.rows = {r["line"]: r for r in json.loads(rows)["cards"]}

    def test_every_pattern_and_trap_has_an_answer(self):
        self.assertEqual(set(self.key["planted"]), set(self.truth["planted"]))
        self.assertEqual(set(self.key["traps"]), set(self.truth["traps"]))
        self.assertTrue(all(k["keep"] for k in self.key["planted"].values()))
        self.assertFalse(any(k["keep"] for k in self.key["traps"].values()))

    def test_apps_are_the_apps_of_the_planted_sessions(self):
        names = {"claude_code": "Claude Code", "codex": "Codex"}
        for name, k in self.key["planted"].items():
            if k.get("apps") is None:
                continue
            self.assertEqual(k["apps"], sorted({names[i.split(":")[0]] for i in self.truth["planted"][name]["sessions"]}), name)
        self.assertEqual(self.key["planted"]["model"]["apps"], ["Claude Code"])

    def test_the_script_keeps_the_cards_the_key_says_it_decides(self):
        script = {name: k for name, k in self.key["planted"].items() if k.get("decided_by") == "script"}
        self.assertEqual({k["line"] for k in script.values()}, {"briefing", "unchecked_ships", "model_mix"})
        for name, k in script.items():
            # kept by the numbers, or open: the numbers raise it and the review's reading of the sessions keeps it
            self.assertIn(self.rows[k["line"]]["decision"], ("kept", "open"), name)
        # the one card whose apps the key leaves to the script: its row names them
        self.assertIsNone(self.key["planted"]["restarts"]["apps"])
        self.assertEqual(self.rows["briefing"]["apps"], ["claude_code", "codex"])


class SparseFixtureTests(unittest.TestCase):
    """--plant keeps only the named patterns: the history of someone who already works well with AI."""

    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([sys.executable, str(HERE / "eval_fixture.py"), f"{tmp}/home", "--truth", f"{tmp}/truth.json",
                            "--plant", "weekly,links"], check=True, capture_output=True)
            subprocess.run([sys.executable, str(COLLECT), "--days", "365", "--home", f"{tmp}/home", "--out", f"{tmp}/out.json"],
                           check=True, capture_output=True)
            cls.truth = json.loads(Path(f"{tmp}/truth.json").read_text())
            cls.out = json.loads(Path(f"{tmp}/out.json").read_text())
            cls.skill = Path(f"{tmp}/home/.claude/skills/release-notes/SKILL.md").read_text()
        cls.full, _ = build_and_collect_once()

    def test_only_the_named_patterns_are_scored(self):
        self.assertEqual(sorted(self.truth["planted"]), ["links", "weekly"])
        self.assertEqual(self.truth["plant"], ["links", "weekly"])

    def test_the_other_patterns_sessions_are_left_out(self):
        left_out = {i for name, p in self.full["planted"].items() if name not in ("weekly", "links") for i in p.get("sessions", [])}
        self.assertTrue(left_out)
        self.assertFalse(left_out & set(self.truth["ids"]))

    def test_traps_and_kept_patterns_stay(self):
        self.assertEqual({k: len(v) for k, v in self.truth["traps"].items()}, {k: len(v) for k, v in self.full["traps"].items()})
        for name in ("weekly", "links"):
            self.assertEqual(self.truth["planted"][name]["sessions"], self.full["planted"][name]["sessions"])
            self.assertLessEqual(set(self.truth["planted"][name]["sessions"]), set(self.truth["ids"]))

    def test_no_retyped_rules_and_no_stale_skill(self):
        self.assertFalse(any("cite your sources" in p["phrase"].lower() for p in self.out["repeated_instructions"]))
        self.assertIn("Ledgerly", self.skill)
        self.assertNotIn("PennyPlan", self.skill)

    def test_every_retyped_phrase_comes_from_a_planted_pattern_or_a_trap(self):
        # the plain sessions plant nothing the collector lists as retyped, so every phrase a review could keep is scored
        scored = [i for p in self.truth["planted"].values() for i in p.get("sessions", [])]
        scored += [i for ids in self.truth["traps"].values() for i in ids]
        for phrase in self.out["repeated_instructions"]:
            self.assertTrue(any(i in json.dumps(phrase) for i in scored), phrase["phrase"])

    def test_the_weekly_summary_is_still_a_repeat(self):
        self.assertTrue(any("weekly notes" in r["opener"] for r in self.out["automation"]["repeats"]))


def build_and_collect_once():
    with tempfile.TemporaryDirectory() as tmp:
        return build_and_collect(tmp)


if __name__ == "__main__":
    unittest.main()
