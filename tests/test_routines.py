"""Suggested routines: the list a review reads, the scheduled tasks it compares with, and the one card that holds them."""
import copy, datetime as dt, json, os, re, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "plugins/second-look/skills/second-look/scripts"
sys.path.insert(0, str(SCRIPTS))
import check_report as check  # noqa: E402
import collect  # noqa: E402
import routines  # noqa: E402

NOW = dt.datetime(2026, 11, 29, 20, tzinfo=dt.timezone.utc)
CANDIDATES = json.loads((ROOT / "tests/fixtures/sample-candidates.json").read_text())
WINDOW = ROOT / "tests/fixtures/sample-collector.json"
TEMPLATE = (ROOT / "plugins/second-look/skills/second-look/report-template.html").read_text()


def row(text, days_ago, source="claude_code", unattended=False, project="p1"):
    return {"source": source, "session": f"{text}-{days_ago}", "start": NOW - dt.timedelta(days=days_ago), "first": text,
            "unattended": unattended, "project": project}


class OpenerListTests(unittest.TestCase):
    def listed(self, *rows):
        out = collect.routine_openers(list(rows), NOW)
        return out, [line for lines in out["openers"].values() for line in lines]

    def test_a_request_in_chinese_is_listed(self):
        # word matching keeps only English words of 4+ letters, so these never counted as repeats
        text = "帮我整理这个文件夹"
        self.assertEqual(collect.request_words(text), set())
        out, lines = self.listed(row(text, 3))
        self.assertEqual(out["openers_total"], 1)
        self.assertTrue(lines[0].endswith(text), lines)
        self.assertRegex(lines[0], r"^claude_code:[0-9a-f]{8} 2026-11-2\d [A-Z][a-z]{2} ")

    def test_only_typed_requests_from_the_last_60_days_in_apps_that_log_starts(self):
        out, lines = self.listed(row("check the tracker", 1), row("scheduled summary", 1, unattended=True),
                                 row("an old request", 61), row("a request in Grok Build", 1, source="cursor"), row("go on", 1))
        self.assertEqual((out["openers_total"], len(lines)), (1, 1))

    def test_a_long_list_keeps_the_newest_and_says_so(self):
        out, lines = self.listed(*[row(f"request number {i}", i / 20) for i in range(collect.ROUTINE_OPENERS + 5)])
        self.assertEqual((out["openers_total"], out["openers_listed"], len(lines)),
                         (collect.ROUTINE_OPENERS + 5, collect.ROUTINE_OPENERS, collect.ROUTINE_OPENERS))
        self.assertTrue(lines[0].endswith("request number 0"))

    def test_the_days_covered_start_at_the_first_session_found(self):
        out, _ = self.listed(row("check the tracker", 1), row("scheduled summary", 29, unattended=True))
        self.assertEqual((out["from"], out["days"]), ("2026-10-31", 30))
        out, _ = self.listed(row("check the tracker", 1), row("tidy the folder", 59.9), row("long ago", 200))
        self.assertEqual(out["days"], 60)
        self.assertEqual(self.listed()[0]["openers_total"], 0)

    def test_a_codex_automation_run_is_not_a_typed_request(self):
        self.assertEqual(self.listed(row("<heartbeat> check the queue </heartbeat>", 1, source="codex"))[1], [])

    def test_secrets_are_removed(self):
        _, lines = self.listed(row("use key sk-ant-REDACTED to sync", 1))
        self.assertNotIn("sk-ant-REDACTED", lines[0])


class ScheduledTaskTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = self.tmp.name
        self.addCleanup(self.tmp.cleanup)

    def write(self, path, text):
        p = Path(self.home, path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return str(p)

    def claude(self, rows, account="a"):
        return self.write(f"Library/Application Support/Claude/claude-code-sessions/{account}/b/scheduled-tasks.json", json.dumps({"scheduledTasks": rows}))

    def test_state_schedule_and_last_run_of_both_apps(self):
        skill = self.write(".claude/scheduled-tasks/tidy/SKILL.md", "---\nname: tidy\ndescription: Lists merged branches.\n---\nDo it.")
        self.claude([{"id": "tidy", "displayName": "Weekly tidy", "cronExpression": "0 9 * * 1", "enabled": False,
                      "filePath": skill, "lastRunAt": "2026-11-23T17:00:00.000Z"}])
        self.write(".codex/automations/x/automation.toml", 'name = "Deps \\"weekly\\""\nprompt = "List them.\\nBriefly."\nstatus = "ACTIVE"\nrrule = "FREQ=WEEKLY"\n')
        out = collect.scheduled_tasks(self.home)
        claude, codex = out["tasks"]
        self.assertEqual((claude["name"], claude["does"], claude["schedule"], claude["on"]), ("Weekly tidy", "Lists merged branches.", "0 9 * * 1", False))
        self.assertTrue(claude["last_run"].startswith("2026-11-2"))
        self.assertEqual((codex["name"], codex["does"], codex["schedule"], codex["on"], codex["last_run"]),
                         ('Deps "weekly"', "List them. Briefly.", "FREQ=WEEKLY", True, None))

    def test_a_task_with_no_saved_state_is_neither_on_nor_off(self):
        self.write(".claude/scheduled-tasks/old/SKILL.md", "---\nname: old\ndescription: Old one.\n---\n")
        [task] = collect.scheduled_tasks(self.home)["tasks"]
        self.assertIsNone(task["on"])

    def test_two_accounts_with_one_task_give_the_copy_that_ran_last(self):
        self.claude([{"id": "t", "enabled": False, "lastRunAt": "2026-10-01T00:00:00Z"}], "a")
        self.claude([{"id": "t", "enabled": True, "lastRunAt": "2026-11-01T00:00:00Z"}], "z")
        [task] = collect.scheduled_tasks(self.home)["tasks"]
        self.assertTrue(task["on"])

    def test_every_way_codex_can_quote_text(self):
        self.write(".codex/automations/a/automation.toml", "name = 'Deps'  # mine\nprompt = \"\"\"List \"old\" ones.\nBriefly.\"\"\"\nstatus = 'PAUSED'\n")
        [task] = collect.scheduled_tasks(self.home)["tasks"]
        self.assertEqual((task["name"], task["does"], task["on"]), ("Deps", 'List "old" ones. Briefly.', False))
        self.write(".codex/automations/b/automation.toml", "version = 9\n")
        self.assertEqual(collect.scheduled_tasks(self.home)["unread"], ["codex"])

    def test_a_broken_file_is_named_and_stops_nothing(self):
        self.write("Library/Application Support/Claude/claude-code-sessions/a/b/scheduled-tasks.json", "{nope")
        self.assertEqual(collect.scheduled_tasks(self.home)["unread"], ["claude_code"])


class PrintTests(unittest.TestCase):
    def test_prints_tasks_then_requests(self):
        r = subprocess.run([sys.executable, str(SCRIPTS / "routines.py"), "--collector", str(WINDOW)], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("- Codex | Dependency check | on | FREQ=WEEKLY;BYDAY=TU | last run: not saved", r.stdout)
        self.assertIn("13 of 13", r.stdout)
        self.assertLess(r.stdout.index("SCHEDULED TASKS"), r.stdout.index("claude_code:00000100"))


    def test_a_long_list_comes_in_parts_that_lose_nothing(self):
        whole = "\n".join(["TASKS", "", "[one]"] + [f"line {i} 帮我整理这个文件夹" * 4 for i in range(900)])
        pages = routines.parts(whole)
        self.assertGreater(len(pages), 2)
        self.assertTrue(all(len(p.encode()) <= routines.PART_BYTES for p in pages))
        self.assertTrue(all(p.startswith("[one]\n") for p in pages[1:]))
        self.assertEqual("\n".join([pages[0]] + [p[len("[one]\n"):] for p in pages[1:]]), whole)

    def test_read_marks_sit_inside_the_list_and_not_at_its_end(self):
        # a real review searched two of four parts for keywords, then copied the count off the last line
        data = {"routines": {"from": "a", "to": "b", "days": 60, "openers_listed": 90, "openers_total": 90, "scheduled_tasks": {"tasks": [], "unread": [], "note": ""},
                             "openers": {"p": [f"codex:{i:08x} request" for i in range(50)], "q": [f"codex:{i:08x} more" for i in range(40)]}}}
        self.assertEqual(list(routines.marks(data)), [20, 60])
        lines = routines.text(data).split("\n")
        self.assertEqual([lines[i - 1].split()[0] for i, x in enumerate(lines) if x.startswith("READ MARK")], ["codex:00000013", "codex:00000009"])
        self.assertEqual([x.split()[-1] for x in lines if x.startswith("READ MARK")], list(routines.marks(data).values()))
        self.assertNotIn("READ MARK", "\n".join(lines[-20:]))
        data["routines"]["openers"] = {"p": ["codex:1 a"]}
        self.assertEqual(list(routines.marks(data)), [1])
        data["routines"]["openers"] = {}
        self.assertEqual(routines.marks(data), {})

    def test_the_last_part_ends_the_list(self):
        run = lambda n: subprocess.run([sys.executable, str(SCRIPTS / "routines.py"), "--collector", str(WINDOW), "--part", n], capture_output=True, text=True, encoding="utf-8")
        self.assertIn("END OF THE LIST", run("1").stdout.splitlines()[-1])
        self.assertNotEqual(run("2").returncode, 0)


class CardTests(unittest.TestCase):
    def setUp(self):
        self.record = copy.deepcopy(CANDIDATES)
        self.c = next(c for c in self.record["candidates"] if c.get("card") == "p-routines")

    def problems(self, html=TEMPLATE):
        return check.routines_problems(html, self.record) + check.routine_request_problems(html, self.record, [WINDOW])

    def found(self, words, html=TEMPLATE):
        out = self.problems(html)
        self.assertTrue(any(words in p for p in out), out)

    def test_the_sample_passes(self):
        self.assertEqual(self.problems(), [])

    def test_the_count_in_the_prompt_is_the_number_of_requests_cited(self):
        self.found('"Job tracker summary" and how often they asked for it (6 times)', TEMPLATE.replace("Asked 6 times", "Asked 9 times"))

    def test_the_card_says_how_many_routines(self):
        self.found("the summary says how many routines the card suggests (3)", TEMPLATE.replace("Three examples from your sessions", "Some of your work"))
        self.found("the summary says how many", TEMPLATE.replace("Three examples from your sessions", "Five examples from your sessions"))
        self.found("the action says 4 routines", TEMPLATE.replace("look for more routines and", "go through these 4 routines and"))

    def test_the_prompt_looks_for_more_and_lets_them_choose(self):
        self.found('must say "Look for more before we choose"', TEMPLATE.replace("Look for more before we choose", "Go through these with me"))
        self.found('must say "ask me to sort them"', TEMPLATE.replace("ask me to sort them", "pick the best ones"))

    def test_the_prompt_never_creates_a_routine_before_talking_it_through(self):
        self.found('must say "Don\'t create or change anything yet"', TEMPLATE.replace("Don't create or change anything yet", "Create all of these now"))
        self.found('must say "Create it only after I say yes"', TEMPLATE.replace("Create it only after I say yes", "Create it"))

    def test_a_card_from_the_last_review_is_checked_like_a_new_one(self):
        self.c["from_last_review"] = "2026-11-15"
        self.assertEqual(self.problems(), [])
        del self.c["routines"]
        self.found("needs routines")

    def test_a_review_with_no_routine_still_read_the_whole_list(self):
        self.record["candidates"].remove(self.c)
        self.assertEqual(self.problems(), [])
        for skipped in ([], ["0000"], 13, None):
            self.record["routines_read"] = skipped
            self.found("routines_read has 0 of the 1 read marks")

    def test_the_saving_follows_from_the_count_and_the_days_covered(self):
        self.found("should say about 7 requests a month (13 requests in 60 days)", TEMPLATE.replace("starting about 7 requests", "starting about 6 requests"))
        self.assertEqual([check.routine_saving(9, d) for d in (60, 45, 30, 10)], [5, 6, 9, 9])

    def test_requests_on_one_day_count_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "h.json")
            path.write_text(WINDOW.read_text().replace("codex:0000010b 2026-11-05 Thu", "codex:0000010b 2026-11-19 Thu"))
            out = check.routine_request_problems(TEMPLATE, self.record, [path])
        self.assertTrue(any("same day; a day counts once" in p for p in out), out)
        self.assertTrue(any("rests on requests from 2 days" in p for p in out), out)

    def test_a_request_counts_once(self):
        self.c["routines"][1]["evidence"].append("claude_code:00000100")
        self.found("claude_code:00000100 is counted more than once")

    def test_a_request_nobody_typed_does_not_count(self):
        self.c["routines"][0]["evidence"][0] = "claude_code:00000001"
        self.found("doesn't list as typed by hand")

    def test_two_requests_are_too_few_unless_the_request_names_a_period(self):
        tidy = self.c["routines"][2]
        self.c["evidence"].remove(tidy["evidence"].pop())
        html = TEMPLATE.replace("Asked 3 times", "Asked 2 times")
        self.found('"Branch tidy-up" rests on requests from 2 days', html)
        tidy["names_period"] = True
        # its requests leave the saving: 10 in 60 days, so 5 a month
        self.assertEqual(self.problems(html.replace("starting about 7 requests", "starting about 5 requests")), [])

    def test_every_routine_shares_one_card(self):
        self.record["candidates"][0]["routines"] = self.c["routines"][:1]
        self.found("every suggested routine goes on that one card")
        self.record["candidates"][0].update(card="p-routines")
        self.found("has 2 kept candidates")

    def test_a_few_examples_at_most(self):
        self.c["routines"] += [{"name": f"r{i}", "evidence": [f"codex:{i:08x}"]} for i in range(2)]
        self.found("suggests 5 routines; keep the 3")

    def test_requests_from_before_the_window_can_be_cited_on_this_card_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = json.loads(WINDOW.read_text())
            old = {"claude_code:00000100"}
            history = copy.deepcopy(data)
            history["preflight"]["all_history"] = True
            data.pop("routines")
            data["session_ids"]["claude_code"] = data["session_ids"]["claude_code"].replace(" 00000100", "")
            paths = [os.path.join(tmp, n) for n in ("window.json", "history.json")]
            for path, body in zip(paths, (data, history)):
                Path(path).write_text(json.dumps(body))
            early = lambda: [p for p in check.evidence_problems(TEMPLATE, self.record, paths) if "before the review window" in p]
            self.assertEqual(early(), [])
            self.record["candidates"][0]["evidence"] = list(old) + self.record["candidates"][0]["evidence"]
            self.assertEqual(len(early()), 1)


if __name__ == "__main__":
    unittest.main()
