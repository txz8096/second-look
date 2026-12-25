"""Synthetic data only: what counts as a check the AI ran after its last code edit.

Every case edits a file, takes one step and commits. The same step is read from a Claude Code log and a Codex log,
and the two have to agree."""
import json
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from test_untested_ships import APP, bash, claude, codex, patch, shell, write

EDIT, COMMIT = write(f"{APP}/app.py"), bash("git commit -am x")
CODEX_EDIT, CODEX_COMMIT = patch("app.py"), shell("git commit -am x")


def skill(name):
    return "Skill", {"skill": name}


def typed(name):
    return f"<command-message>{name}</command-message>\n<command-name>/{name}</command-name>"


def helper(request):
    return "Agent", {"description": "Helper", "prompt": request}


def codex_says(text):
    return {"type": "message", "role": "user", "content": [{"type": "input_text", "text": text}]}


def codex_helper(request):
    return {"type": "function_call", "name": "spawn_agent", "arguments": json.dumps({"message": request})}


def codex_loads(name):
    return shell(f"sed -n '1,200p' /home/pat/.codex/skills/{name}/SKILL.md")


def codex_typed(name):
    return codex_says(f"<skill>\n<name>{name}</name>\n<path>/home/pat/.agents/skills/{name}/SKILL.md</path>\nSteps.\n</skill>")


class CheckCounting(unittest.TestCase):
    def assertCounted(self, row, counted):
        self.assertEqual((row["agent_checked"], row["unchecked_ships"]), (counted, 0 if counted else 1))
        self.assertTrue(row["shipped"])

    def both(self, counted, *commands):
        """The same shell commands between the edit and the commit, in each app."""
        with self.subTest(commands, app="claude"):
            self.assertCounted(claude(EDIT, *map(bash, commands), COMMIT), counted)
        with self.subTest(commands, app="codex"):
            self.assertCounted(codex(CODEX_EDIT, *map(shell, commands), CODEX_COMMIT), counted)

    # a verify or review skill counts once it did something

    def test_a_skill_that_did_something_counts(self):
        for name in ("verify", "code-review", "mattpocock-skills:code-review", "ship-checks", "review-pr", "webapp-testing"):
            for command in ("npm run dev", "git diff", "python3 scripts/demo.py --sample"):
                with self.subTest(name, command=command):
                    self.assertCounted(claude(EDIT, skill(name), bash(command), COMMIT), True)
                    self.assertCounted(claude(EDIT, typed(name), bash(command), COMMIT), True)
                    self.assertCounted(codex(CODEX_EDIT, codex_loads(name), shell(command), CODEX_COMMIT), True)
                    self.assertCounted(codex(CODEX_EDIT, codex_typed(name), shell(command), CODEX_COMMIT), True)
                    self.assertCounted(codex(CODEX_EDIT, codex_says(f"${name}"), shell(command), CODEX_COMMIT), True)

    def test_reading_the_change_or_a_helper_counts_inside_a_skill(self):
        self.assertCounted(claude(EDIT, skill("code-review"), ("Read", {"file_path": f"{APP}/app.py"}), COMMIT), True)
        self.assertCounted(claude(EDIT, skill("code-review"), helper("Go through app.py"), COMMIT), True)
        self.assertCounted(codex(CODEX_EDIT, codex_typed("code-review"), codex_helper("Go through app.py"), CODEX_COMMIT), True)

    def test_a_skill_that_did_nothing_does_not_count(self):
        idle = ("git status", "git add -A", "echo done", "ls", "mkdir -p out", "npm install", "# nothing here", "node --version",
                "lsof -i :3000", "uv sync", "cat > notes.txt <<'E'\nhi\nE", "git add -A # diff", "A=1 B=2")
        for name in ("verify", "code-review"):
            for steps in ((), *((c,) for c in idle)):
                with self.subTest(name, steps=steps):
                    self.assertCounted(claude(EDIT, skill(name), *map(bash, steps), COMMIT), False)
                    self.assertCounted(claude(EDIT, typed(name), *map(bash, steps), COMMIT), False)
                    self.assertCounted(codex(CODEX_EDIT, codex_loads(name), *map(shell, steps), CODEX_COMMIT), False)
                    self.assertCounted(codex(CODEX_EDIT, codex_typed(name), *map(shell, steps), CODEX_COMMIT), False)

    def test_reading_the_skill_itself_is_not_doing_something(self):
        path = "/home/pat/.claude/skills/verify/references/steps.md"
        self.assertCounted(claude(EDIT, skill("verify"), ("Read", {"file_path": path}), bash(f"cat '{path}'"), COMMIT), False)
        self.assertCounted(codex(CODEX_EDIT, codex_loads("verify"), codex_loads("verify"), CODEX_COMMIT), False)

    def test_other_skills_do_not_count(self):
        for name in ("wonder-ship-it", "review-brief", "weekly-review", "docx"):
            with self.subTest(name):
                self.assertCounted(claude(EDIT, skill(name), bash("git diff"), COMMIT), False)
                self.assertCounted(codex(CODEX_EDIT, codex_loads(name), shell("git diff"), CODEX_COMMIT), False)

    def test_an_edit_after_the_skill_needs_something_run_again(self):
        self.assertCounted(claude(EDIT, skill("verify"), bash("npm run dev"), EDIT, COMMIT), False)
        self.assertCounted(claude(EDIT, skill("verify"), bash("npm run dev"), EDIT, bash("git diff"), COMMIT), False)
        self.assertCounted(claude(EDIT, skill("verify"), bash("npm run dev"), EDIT, bash("npm run dev"), COMMIT), True)

    def test_a_skill_stops_covering_work_after_the_next_message(self):
        self.assertCounted(claude(EDIT, skill("verify"), bash("npm run dev"), "Now make the header blue.", EDIT, bash("npm run dev"), COMMIT), False)

    def test_a_skill_before_the_edit_does_not_cover_it_by_reading(self):
        self.assertCounted(claude(skill("verify"), EDIT, bash("git diff"), COMMIT), False)

    def test_codex_loads_and_acts_in_one_call(self):
        load = "cat /home/pat/.codex/skills/verify/SKILL.md"
        self.assertCounted(codex(CODEX_EDIT, shell(f"{load} && git diff"), CODEX_COMMIT), True)
        self.assertCounted(codex(CODEX_EDIT, shell(f"{load} && git status"), CODEX_COMMIT), False)
        self.assertCounted(codex(CODEX_EDIT, shell("cat > skills/verify/SKILL.md <<'E'\nx\nE"), shell("git diff"), CODEX_COMMIT), False)

    def test_a_shell_variable_in_a_message_is_not_a_skill(self):
        self.assertCounted(codex(CODEX_EDIT, codex_says("why is $test unset?"), shell("npm run dev"), CODEX_COMMIT), False)

    def test_long_commands_stay_fast(self):
        for text in ("a" * 200_000, "a=" * 100_000, "a/" * 100_000, "curl " * 20_000):
            start = time.monotonic()
            codex(shell(f"cat > a.b64 <<'EOF'\n{text}\nEOF"), shell(f"X={text}"), shell(text))
            self.assertLess(time.monotonic() - start, 5, text[:10])

    # running the app

    def test_asking_the_running_app_for_a_page_counts(self):
        for url in ("localhost", "http://localhost:3000/api", "'http://127.0.0.1:8000/'", '"http://localhost:3000"'):
            self.both(True, "npm run dev", f"curl -s {url}")
        self.both(True, "npm run dev & sleep 2 && curl -s localhost:3000 | head")
        self.both(True, "code=$(curl -s -o /dev/null -w '%{http_code}' http://localhost:3000)")

    def test_starting_the_app_or_asking_another_site_does_not_count(self):
        self.both(False, "npm run dev")
        self.both(False, "curl -s https://example.com/data.json")
        self.both(False, "curl -s https://example.com/localhost.html")
        self.both(False, "curl https://example.com -H 'Origin: http://localhost:3000'")
        self.both(False, "curl https://example.com -o a; echo localhost")
        self.both(False, "echo curl localhost")
        self.both(False, "until curl -s localhost:3000; do sleep 1; done")

    def test_running_the_changed_file_counts(self):
        for command in ("python3 app.py --sample", f"python3 {APP}/app.py", "./app.py", "uv run python -u app.py | head",
                        "DEBUG=1 python3 ./app.py", f'python3 "{APP}/app.py"', ".venv/bin/python app.py",
                        "timeout 10 python3 app.py", "(python3 app.py)"):
            self.both(True, command)

    def test_running_another_file_does_not_count(self):
        for command in ("python3 make_data.py", "python3 other/app.py", "/elsewhere/app.py", "git add app.py", "cat app.py",
                        "python3 make_data.py app.py"):
            self.both(False, command)

    # helper agents

    def test_a_helper_asked_to_review_the_change_counts(self):
        for request in ("Review the diff for bugs", "Review these changes", "Do a code review of the branch",
                        "Look through app.py for regressions", "verify the totals", "Context first.\nReview the diff.",
                        "Audit the diff", "Review my implementation"):
            with self.subTest(request):
                row = claude(EDIT, helper(request), COMMIT)
                self.assertCounted(row, True)
                self.assertEqual(row["delegations"], {"check": 1})
                self.assertCounted(codex(CODEX_EDIT, codex_helper(request), CODEX_COMMIT), True)

    def test_a_helper_asked_for_something_else_does_not_count(self):
        for request in ("Find where the header is defined", "Review the docs and list the endpoints", "Build the settings page",
                        "Look for errors in the logs", "Search the docs for issues", "Review the PR template"):
            with self.subTest(request):
                self.assertCounted(claude(EDIT, helper(request), COMMIT), False)
                self.assertCounted(codex(CODEX_EDIT, codex_helper(request), CODEX_COMMIT), False)

    # what already counted

    def test_tests_and_browsers_still_count(self):
        self.both(True, "npm test")
        self.assertCounted(claude(EDIT, ("mcp__playwright__browser_navigate", {"url": "http://localhost:3000"}), COMMIT), True)
        self.both(False)


if __name__ == "__main__":
    unittest.main()
