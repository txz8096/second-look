"""select_cards.py decides which cards the counts keep. Every fixture is synthetic."""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "plugins/second-look/skills/second-look/scripts/select_cards.py")
spec = importlib.util.spec_from_file_location("select_cards", SCRIPT)
select_cards = importlib.util.module_from_spec(spec)
spec.loader.exec_module(select_cards)


def window_run(**blocks):
    return {"preflight": {"from": "2026-11-16", "to": "2026-11-29", "all_history": False}, **blocks}


def day(source, date, **counts):
    return {"source": source, "days": [{"date": date, **counts}]}


def history(*rows):
    return {"preflight": {"from": "1969-12-31", "to": "2026-11-29", "all_history": True}, "cube": list(rows)}


def decided(run, past=None):
    return {r["line"]: r for r in select_cards.select(run, past or history())}


class UsageLineTests(unittest.TestCase):
    def test_long_sessions_need_a_tenth_of_usage(self):
        for share, want in ((0.1, "kept"), (0.099, "dropped")):
            self.assertEqual(decided(window_run(usage={"long_share": share}))["long_sessions"]["decision"], want)

    def test_the_model_card_keeps_its_own_line_of_5_percent_beside_other_cards(self):
        # a share between 5% and a tenth is still a card, however large the other cards are
        light = {"level": "strongest", "light_share": 0.07}
        rows = decided(window_run(usage={"long_share": 0.7, "strongest_light": light}))
        self.assertEqual(rows["model_mix"]["decision"], "kept")
        self.assertIn("7%", rows["model_mix"]["reason"])
        light["light_share"] = 0.049
        self.assertEqual(decided(window_run(usage={"strongest_light": light}))["model_mix"]["decision"], "dropped")

    def test_the_cheapest_model_gets_no_model_card(self):
        rows = decided(window_run(usage={"strongest_light": {"level": "cheapest", "light_share": 0.4}}))
        self.assertEqual(rows["model_mix"]["decision"], "dropped")

    def test_no_ranked_model_gives_no_row(self):
        self.assertNotIn("model_mix", decided(window_run(usage={"long_share": 0.2, "strongest_light": None})))

    def test_a_helper_agent_card_goes_when_the_long_session_card_covers_it(self):
        helpers = {"read_heavy_usage_share": 0.3, "lookup_carry_share_without_long": 0.004}
        self.assertEqual(decided(window_run(usage={"long_share": 0.8}, delegation=helpers))["helper_agent"]["decision"], "dropped")
        self.assertEqual(decided(window_run(usage={"long_share": 0.05}, delegation=helpers))["helper_agent"]["decision"], "kept")
        helpers["lookup_carry_share_without_long"] = 0.005
        self.assertEqual(decided(window_run(usage={"long_share": 0.8}, delegation=helpers))["helper_agent"]["decision"], "kept")
        helpers["read_heavy_usage_share"] = 0.09
        self.assertEqual(decided(window_run(delegation=helpers))["helper_agent"]["decision"], "dropped")


class HabitLineTests(unittest.TestCase):
    def briefing(self, briefed, briefable):
        return decided(window_run(), history(day("codex", "2026-11-20", briefed=briefed, briefable=briefable, unbriefed_rework=3)))["briefing"]

    def test_a_briefing_card_needs_under_half(self):
        self.assertEqual(self.briefing(49, 100)["decision"], "kept")
        self.assertEqual(self.briefing(50, 100)["decision"], "dropped")

    def test_an_output_check_card_needs_under_a_quarter(self):
        for checked, want in ((24, "kept"), (25, "dropped")):
            rows = decided(window_run(), history(day("codex", "2026-11-20", checked=checked, build=100)))
            self.assertEqual(rows["output_checks"]["decision"], want)
            self.assertEqual(rows["output_checks"]["already_done"], [checked, 100])

    def test_a_habit_needs_ten_sessions(self):
        self.assertEqual(self.briefing(0, 9)["decision"], "dropped")
        self.assertEqual(self.briefing(0, 10)["decision"], "kept")

    def test_only_days_in_the_review_window_count(self):
        past = history(day("codex", "2026-11-15", briefed=0, briefable=500), day("codex", "2026-11-16", briefed=6, briefable=10),
                       day("codex", "2026-11-29", briefed=6, briefable=10), day("codex", "2026-11-30", briefed=0, briefable=500))
        self.assertEqual(decided(window_run(), past)["briefing"]["already_done"], [12, 20])

    def test_a_card_names_only_the_apps_missing_the_habit(self):
        past = history(day("codex", "2026-11-20", briefed=2, briefable=2), day("claude_code", "2026-11-20", briefed=1, briefable=20, unbriefed_rework=3))
        self.assertEqual(decided(window_run(), past)["briefing"]["apps"], ["claude_code"])

    def test_no_sessions_give_no_row(self):
        self.assertNotIn("briefing", decided(window_run()))

    def test_unchecked_ships_drop_when_more_than_half_check_first(self):
        checks = {"unchecked_ships": 8, "sessions_shipped": 40, "shipped_checked": 30}
        self.assertEqual(decided(window_run(agent_checks=checks))["unchecked_ships"]["decision"], "dropped")
        checks["shipped_checked"] = 20
        self.assertEqual(decided(window_run(agent_checks=checks))["unchecked_ships"]["decision"], "open")


class RecordTests(unittest.TestCase):
    ROWS = select_cards.select(
        window_run(usage={"long_share": 0.6}, delegation={"read_heavy_usage_share": 0.04}),
        history(day("codex", "2026-11-20", briefed=5, briefable=20, unbriefed_rework=3)))

    def setUp(self):
        self.record = {"candidates": [{**json.loads(json.dumps(r)), "id": r["line"]} for r in self.ROWS]}
        self.by = {c["line"]: c for c in self.record["candidates"]}

    def problems(self, **page):
        return select_cards.record_problems(self.record, self.ROWS, page)

    def test_the_printed_rows_pass(self):
        self.assertEqual([(r["line"], r["decision"]) for r in self.ROWS],
                         [("long_sessions", "kept"), ("helper_agent", "dropped"), ("briefing", "kept")])
        self.assertEqual(self.problems(), [])

    def test_a_dropped_card_cannot_be_kept(self):
        self.by["helper_agent"]["decision"] = "kept"
        self.assertEqual(len(self.problems()), 1)
        self.assertIn("select_cards.py drops it", self.problems()[0])

    def test_a_dropped_card_cannot_be_kept_under_no_line(self):
        self.record["candidates"].append({"area": "delegation", "decision": "kept", "evidence": ["delegation"]})
        self.assertIn("without its line", " ".join(self.problems()))

    def test_a_kept_card_in_a_counted_area_names_its_line(self):
        self.record["candidates"].append({"area": "delegation", "decision": "kept", "evidence": ["codex:00000001", "codex:00000002"]})
        self.assertIn("a kept delegation candidate has no line", " ".join(self.problems()))

    def test_a_kept_card_needs_its_own_reason_to_be_dropped(self):
        self.by["briefing"]["decision"] = "dropped"
        self.assertIn("select_cards.py keeps it", " ".join(self.problems()))
        # a trend elsewhere is no reason to drop it
        self.by["briefing"]["reason"] = "Corrections fell over the same weeks, so there's no visible cost yet"
        self.assertIn("select_cards.py keeps it", " ".join(self.problems()))
        # a known reason has to hold up as well
        ids = {"codex:00000001", "codex:00000002"}
        for because, page, fix, fixed_page in (
                ("rule_already_saved", {}, {"existing_rule": {"file": "AGENTS.md", "rule": "Say what done looks like."}}, {}),
                ("sessions_dont_show_it", {"ids": ids}, {"evidence": sorted(ids)}, {"ids": ids}),
                ("too_few_sessions", {}, {}, {"sparse": True}),
                ("settled_last_review", {"settled": {"Another one"}}, {"settled_as": "Brief before new work"}, {"settled": {"Brief before new work"}})):
            with self.subTest(because=because):
                self.by["briefing"].update(dropped_because=because, evidence=["x:1", "x:2"], existing_rule=None)
                self.assertIn("select_cards.py keeps it", " ".join(self.problems(**page)))
                self.by["briefing"].update(fix)
                self.assertEqual(self.problems(**fixed_page), [])

    def test_a_card_from_the_last_review_cannot_be_dropped_without_a_reason(self):
        self.by["briefing"].update(decision="dropped", from_last_review="2026-11-15")
        self.assertIn("select_cards.py keeps it", " ".join(self.problems()))

    def test_a_card_names_the_apps_that_miss_the_habit(self):
        self.by["briefing"]["card"] = "p-brief"
        self.assertEqual(self.problems(apps={"p-brief": {"codex"}}), [])
        for apps in ({"codex", "claude_code"}, {"cursor"}):
            self.assertIn("Name exactly those", " ".join(self.problems(apps={"p-brief": apps})))
        # a card that also rests on something the review read can name more
        self.record["candidates"].append({"area": "corrections", "decision": "kept", "card": "p-brief", "evidence": []})
        self.assertEqual(self.problems(apps={"p-brief": {"codex", "claude_code"}}), [])

    def test_a_helper_card_stands_when_the_card_covering_it_goes(self):
        rows = select_cards.select(window_run(usage={"long_share": 0.6}, delegation={
            "read_heavy_usage_share": 0.3, "lookup_carry_share_without_long": 0.001}), history())
        long, helper = record = json.loads(json.dumps(rows))
        helper["decision"] = "kept"
        self.assertIn("select_cards.py drops it", " ".join(select_cards.record_problems({"candidates": record}, rows)))
        long.update(decision="dropped", dropped_because="too_few_sessions")
        self.assertEqual(select_cards.record_problems({"candidates": record}, rows, {"sparse": True}), [])

    def test_a_helper_card_goes_when_a_carried_long_session_card_covers_it(self):
        rows = select_cards.select(window_run(usage={"long_share": 0.08}, delegation={
            "read_heavy_usage_share": 0.12, "lookup_carry_share_without_long": 0.004}), history())
        long, helper = record = json.loads(json.dumps(rows))
        self.assertEqual((long["decision"], helper["decision"]), ("dropped", "kept"))
        long.update(decision="kept", card="p-long")
        self.assertIn("already covers its saving", " ".join(select_cards.record_problems({"candidates": record}, rows, {"carried": ["p-long"]})))
        helper["decision"] = "dropped"
        self.assertEqual(select_cards.record_problems({"candidates": record}, rows, {"carried": ["p-long"]}), [])

    def test_a_card_on_untested_edits_needs_no_line(self):
        self.record["candidates"].append({"area": "verification", "decision": "kept", "evidence": ["agent_checks"], "already_done": [5, 60]})
        rows = self.ROWS + select_cards.select(window_run(agent_checks={"unchecked_ships": 2, "sessions_shipped": 20, "shipped_checked": 18}), history())
        self.record["candidates"].append(json.loads(json.dumps(rows[-1])))
        self.assertEqual(select_cards.record_problems(self.record, rows, {"edits_checked": [5, 60]}), [])
        self.assertIn("without its line", " ".join(select_cards.record_problems(self.record, rows, {"edits_checked": [6, 60]})))

    def test_a_limits_card_can_cite_the_biggest_sessions(self):
        rows = select_cards.select(window_run(usage={"long_share": 0.04}), history())
        limits = {"area": "usage", "decision": "kept", "evidence": ["usage.limit_hits", "usage.biggest"]}
        self.assertEqual(select_cards.record_problems({"candidates": [*rows, limits]}, rows), [])

    def test_a_usage_card_cites_what_counts_its_share(self):
        self.record["candidates"].append({"area": "usage", "decision": "kept", "evidence": ["codex:00000001", "codex:00000002"]})
        self.assertIn("cites only sessions", " ".join(self.problems()))

    def test_a_saved_rule_names_a_file_that_exists(self):
        self.by["briefing"].update(decision="dropped", dropped_because="rule_already_saved",
                                   existing_rule={"file": "/no/such/AGENTS.md", "rule": "Say what done looks like."})
        self.assertIn("existing_rule", " ".join(self.problems()))
        self.by["briefing"]["existing_rule"]["file"] = SCRIPT
        self.assertEqual(self.problems(), [])

    def test_a_usage_card_under_its_line_cannot_leave_its_line_out(self):
        rows = select_cards.select(window_run(usage={"long_share": 0.04}), history())
        record = [*json.loads(json.dumps(rows)), {"area": "usage", "decision": "kept", "evidence": ["usage.long_sessions"]}]
        self.assertIn("without its line", " ".join(select_cards.record_problems({"candidates": record}, rows)))

    def test_cards_from_a_first_report_keep_their_numbers(self):
        for c in self.record["candidates"]:
            c.update(from_first_report=True, decision="dropped", already_done=[1, 2])
        self.assertEqual(self.problems(full_year=True), [])
        self.assertIn("select_cards.py keeps it", " ".join(self.problems()))   # an ordinary review has no first report to keep

    def test_a_review_narrowed_to_an_app_is_not_judged_on_every_app(self):
        self.record = {"review": {"only": "Codex"}, "candidates": []}
        self.assertEqual(self.problems(), [])

    def test_counts_and_rows_are_copied(self):
        self.by["briefing"]["already_done"] = None
        self.assertIn("already_done", " ".join(self.problems()))
        self.record["candidates"] = [c for c in self.record["candidates"] if c["line"] != "briefing"]
        self.assertIn("no candidate has line briefing", " ".join(self.problems()))

    def test_a_card_from_the_last_review_is_left_alone(self):
        self.by["helper_agent"].update(decision="kept", card="p-helper")
        self.assertEqual(select_cards.record_problems(self.record, self.ROWS, {"carried": ["p-helper"]}), [])
        self.by["helper_agent"].update(from_last_review="2026-11-15")
        self.assertEqual(self.problems(), [])


class PageTests(unittest.TestCase):
    """What check_report.py reads off a real report page."""
    def problems(self, change, **dropped):
        sys.path.insert(0, os.path.dirname(SCRIPT))
        import check_report
        run, past = window_run(usage={"long_share": 0.6}, session_ids={}), {**history(), "session_ids": {}}
        rows = [{**r, "decision": "dropped", **dropped} for r in select_cards.select(run, past)]
        with open(os.path.join(ROOT, "plugins/second-look/skills/second-look/report-template.html"), encoding="utf-8") as f:
            html = change(f.read())
        with tempfile.TemporaryDirectory() as folder:
            paths = [os.path.join(folder, name) for name in ("window.json", "history.json")]
            for path, data in zip(paths, (run, past)):
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(data, f)
            return check_report.selection_problems(html, {"candidates": rows}, paths)

    def test_the_sparse_state_is_read_from_the_page(self):
        few = {"dropped_because": "too_few_sessions"}
        self.assertEqual(len(self.problems(lambda html: html, **few)), 1)
        self.assertEqual(self.problems(lambda html: html.replace('id="overview" data-history="full"', 'id="overview" data-history="sparse"'), **few), [])

    def test_a_settled_recommendation_is_one_the_page_names(self):
        for name, want in (("Confirm the plan before editing", 0), ("Brief before big new tasks", 1), ("Something else", 1)):
            with self.subTest(name=name):   # the second one is under "Try more"
                self.assertEqual(len(self.problems(lambda html: html, dropped_because="settled_last_review", settled_as=name)), want)


class CommandTests(unittest.TestCase):
    def run_script(self, *runs):
        with tempfile.TemporaryDirectory() as folder:
            args = []
            for i, run in enumerate(runs):
                path = os.path.join(folder, f"{i}.json")
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(run, f)
                args += ["--evidence", path]
            return subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True)

    def test_the_order_of_the_two_runs_does_not_matter(self):
        a, b = window_run(usage={"long_share": 0.6}), history(day("codex", "2026-11-20", briefed=1, briefable=20, unbriefed_rework=3))
        first, second = self.run_script(a, b), self.run_script(b, a)
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(first.stdout, second.stdout)
        self.assertEqual([r["line"] for r in json.loads(first.stdout)["cards"]], ["long_sessions", "briefing"])

    def test_a_long_first_review_reads_both_runs(self):
        # over 1,000 sessions, a first review reads its history in stages and neither run says all_history
        past = history(day("codex", "2026-11-20", briefed=1, briefable=20, unbriefed_rework=3))
        past["preflight"]["all_history"] = False
        done = self.run_script(window_run(usage={"long_share": 0.6}), past)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual([r["line"] for r in json.loads(done.stdout)["cards"]], ["long_sessions", "briefing"])

    def test_one_run_is_not_enough(self):
        done = self.run_script(window_run())
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("both runs", done.stderr)


if __name__ == "__main__":
    unittest.main()
