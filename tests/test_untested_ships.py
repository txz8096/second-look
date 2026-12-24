"""Synthetic data only: which edits a commit, a push or "ship it" counts as shipped with no test.

Each case goes through the app's own log, so it covers how the edit is read as well as how it is counted."""
import datetime as dt
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import fake_histories as fake
from test_report_data import collect

AT = fake.CUTOFF + dt.timedelta(days=2)
APP = "/work/app"
SCRATCH = "/private/tmp/claude-502/-work-app/0000/scratchpad"
PATCH = "*** Begin Patch\n*** Update File: {}\n@@\n-a\n+b\n*** End Patch"


def write(path, content="x"):
    return "Write", {"file_path": path, "content": content}


def bash(command):
    return "Bash", {"command": command}


def patch(path):
    return {"type": "custom_tool_call", "name": "apply_patch", "input": PATCH.format(path)}


def shell(cmd, workdir=None):
    return {"type": "function_call", "name": "exec_command",
            "arguments": json.dumps({"cmd": cmd, **({"workdir": workdir} if workdir else {})})}


def claude(*calls, cwd=APP):
    """What the collector says about one Claude Code session. A call is (tool, input), or text the user typed."""
    with tempfile.TemporaryDirectory() as home:
        rows = []
        for i, c in enumerate(("Change the app.", *calls)):
            at = {"timestamp": fake.iso(AT + dt.timedelta(minutes=i)), "cwd": cwd}
            if isinstance(c, str):
                rows.append({**at, "type": "user", "message": {"role": "user", "content": c}})
            else:
                rows.append({**at, "type": "assistant", "message": {"role": "assistant", "content": [
                    {"type": "tool_use", "name": c[0], "input": c[1]}]}})
        fake.jsonl(Path(home) / ".claude/projects/app/s.jsonl", rows)
        return result(collect.claude_code(home, fake.CUTOFF))


def codex(*calls, cwd=APP):
    """The same for one Codex session. A call is the logged payload."""
    with tempfile.TemporaryDirectory() as home:
        at = fake.iso(AT)
        rows = [{"timestamp": at, "type": "session_meta", "payload": {"cwd": cwd, "originator": "Codex Desktop", "source": "vscode"}},
                {"timestamp": at, "type": "event_msg", "payload": {"type": "user_message", "message": "Change the app."}}]
        rows += [{"timestamp": at, "type": "response_item", "payload": c} for c in calls]
        fake.jsonl(Path(home) / ".codex/sessions/2026/10/12/s.jsonl", rows)
        return result(collect.codex(home, fake.CUTOFF))


def result(agg):
    row, = collect.sessions_of([agg])
    return row


class UntestedShips(unittest.TestCase):
    def assertShips(self, row, *files):
        """Each entry of files is the list of files one untested ship sent out."""
        self.assertEqual([s["unchecked_edits"] for s in row["unchecked_samples"]], [list(f) for f in files])
        self.assertEqual(row["unchecked_ships"], len(files))

    # a real untested edit still counts

    def test_an_edit_then_a_commit_counts(self):
        row = claude(write(f"{APP}/a.py"), bash("git add -A && git commit -m 'Change a'"))
        self.assertShips(row, ["a.py"])
        self.assertTrue(row["shipped"])

    def test_an_edit_then_ship_it_counts(self):
        self.assertShips(claude(write(f"{APP}/slides.html"), "ship it"), ["slides.html"])

    def test_codex_patches_count(self):
        js = json.dumps(PATCH.format("src/b.ts"))
        for name, call in {
            "raw": patch("src/b.ts"),
            "code that calls the tool": {"type": "custom_tool_call", "name": "exec", "input": f"text(await tools.apply_patch({js}))"},
            "a command list": {"type": "local_shell_call", "name": "shell", "action": '{"command": ["apply_patch", %s]}' % js},
            "a shell command": shell(f"cd {APP} && apply_patch <<'EOF'\n{PATCH.format('src/b.ts')}\nEOF"),
        }.items():
            with self.subTest(name):
                row = codex(call, shell("git commit -am 'Change b'"))
                self.assertShips(row, ["b.ts"])

    def test_every_file_in_a_codex_patch_is_named(self):
        two = patch("src/b.ts")
        two["input"] = two["input"].replace("*** End Patch", "*** Add File: src/my page.ts\n+c\n*** End Patch")
        self.assertShips(codex(two, shell("git commit -am x")), ["b.ts", "my page.ts"])

    # temp and scratchpad folders

    def test_a_scratch_file_is_not_shipped(self):
        for path in (f"{SCRATCH}/click.mjs", "/tmp/click.mjs", "/var/folders/ab/cd/T/click.mjs", "/work/app/../scratchpad/click.mjs"):
            for ship in (bash("git commit -am x"), "ship it"):
                with self.subTest(path=path, ship=ship):
                    row = claude(write(path), ship)
                    self.assertShips(row)
                    self.assertFalse(row["edited"])
                    self.assertFalse(row["shipped"])

    def test_a_scratch_file_does_not_hide_the_real_edit_or_undo_its_check(self):
        self.assertShips(claude(write(f"{APP}/a.py"), write(f"{SCRATCH}/click.mjs"), bash("git commit -am x")), ["a.py"])
        row = claude(write(f"{APP}/a.py"), bash("npm test"), write(f"{SCRATCH}/click.mjs"), bash("git commit -am x"))
        self.assertShips(row)
        self.assertTrue(row["agent_checked"])
        self.assertTrue(row["shipped"])

    def test_a_codex_scratch_patch_is_not_shipped(self):
        self.assertShips(codex(patch("/tmp/probe.py"), shell("git commit -am x")))
        self.assertShips(codex(patch("../../tmp/probe.py"), shell("git commit -am x")))

    def test_a_project_kept_in_a_temp_folder_still_counts(self):
        self.assertShips(claude(write("/tmp/app/a.py"), bash("git commit -am x"), cwd="/tmp/app"), ["a.py"])
        self.assertShips(claude(write("/tmp/clone/a.py"), bash("cd /tmp/clone && git commit -am x")), ["a.py"])

    # worktrees an app keeps inside its own settings folder

    def test_code_in_an_app_worktree_counts(self):
        for tree in (f"{APP}/.claude/worktrees/fix-1", "/home/pat/.codex/worktrees/ab12/app", "/home/pat/.cursor/worktrees/app/ab12"):
            with self.subTest(tree):
                row = claude(write(f"{tree}/src/a.py"), bash("git commit -am x"), cwd=tree)
                self.assertShips(row, ["a.py"])
                self.assertTrue(row["shipped"])
                row = claude(write(f"{tree}/src/a.py"), bash("npm test"), bash("git commit -am x"), cwd=tree)
                self.assertShips(row)
                self.assertTrue(row["agent_checked"])

    def test_prose_and_settings_still_do_not_count(self):
        for path in (f"{APP}/.claude/settings.json", "/home/pat/.codex/config.toml", f"{APP}/.claude/worktrees/fix-1/README.md",
                     f"{APP}/.claude/worktrees/fix-1/.claude/settings.json"):
            with self.subTest(path):
                row = claude(write(path), bash("git commit -am x"))
                self.assertShips(row)
                self.assertFalse(row["edited"])

    # patch text quoted in a file or a command

    def test_a_patch_quoted_in_a_file_is_not_a_second_edit(self):
        quoted = 'item({"name": "apply_patch", "input": f"' + PATCH.format("{value}").replace("\n", "\\n") + '"})'
        for text in (quoted, PATCH.format("other.py")):
            with self.subTest(text=text):
                self.assertShips(claude(write(f"{APP}/notes.md", text), bash("git commit -am x")))
                self.assertShips(claude(write(f"{APP}/fixture.py", text), bash("git commit -am x")), ["fixture.py"])

    def test_a_patch_quoted_inside_a_codex_patch_is_not_a_second_edit(self):
        outer = patch("notes.md")
        outer["input"] = outer["input"].replace("+b", "+*** Begin Patch\n+*** Update File: other.py\n+" + r'"*** Begin Patch\n*** Update File: {v}\n"')
        self.assertShips(codex(outer, shell("git commit -am x")))

    def test_a_command_that_quotes_a_patch_is_still_read_as_a_command(self):
        self.assertShips(claude(write(f"{APP}/a.py"), bash("rg '*** Begin Patch' src; npm test"), bash("git commit -am x")))
        self.assertShips(claude(write(f"{APP}/a.py"), bash("git commit -am 'Read *** Begin Patch right'")), ["a.py"])

    # edits in one repository, the commit in another

    def test_an_edit_in_another_repository_is_not_in_the_commit(self):
        for command in ("git commit -am x", "cd /work/app && git commit -am x", "git -C /work/app commit -am x",
                        "W=/work/app; cd \"$W\" && git commit -F - <<'EOF'\ncd /work/hooks\nEOF"):
            with self.subTest(command):
                row = claude(write("/work/hooks/count.py"), bash(command))
                self.assertShips(row)
                self.assertTrue(row["edited"])
                self.assertFalse(row["shipped"])
        self.assertShips(codex(patch("/work/hooks/count.py"), shell("git commit -am x", workdir=APP), cwd="/work/site"))

    def test_the_edit_counts_once_its_own_repository_is_committed(self):
        for command in ("cd /work/hooks && git commit -am x", "git -C /work/hooks commit -am x", "cd ../hooks; git push",
                        "cd /work/app && git push; cd /work/hooks && git push"):
            with self.subTest(command):
                row = claude(write("/work/hooks/count.py"), bash("git commit -am first"), bash(command))
                self.assertShips(row, ["count.py"])
        self.assertShips(codex(patch("count.py"), shell("git commit -am x", workdir="/work/hooks"), cwd="/work/hooks"), ["count.py"])

    def test_only_the_edits_in_the_commit_are_named(self):
        row = claude(write("/work/hooks/count.py"), write(f"{APP}/a.py"), bash("git commit -am x"), bash("cd /work/hooks && git push"))
        self.assertShips(row, ["a.py"], ["count.py"])

    def test_a_folder_the_log_does_not_settle_still_counts(self):
        self.assertShips(claude(write("/work/hooks/count.py"), bash('cd "$(git rev-parse --show-toplevel)" && git commit -am x')), ["count.py"])
        self.assertShips(claude(write("/work/hooks/count.py"), bash("cd app && git commit -am x"), cwd="/work"), ["count.py"])

    def test_two_folders_of_one_repository_are_one_repository(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder).resolve() / "mono"
            (root / ".git/worktrees/side").mkdir(parents=True)
            (root / ".git/worktrees/side/commondir").write_text("../..\n")
            side = root.parent / "side"
            for p in (root / "web", root / "lib", side):
                p.mkdir()
            (side / ".git").write_text(f"gitdir: {root}/.git/worktrees/side\n")
            for cwd in (root / "web", side):
                with self.subTest(cwd=cwd.name):
                    self.assertShips(claude(write(f"{root}/lib/a.py"), bash("git commit -am x"), cwd=str(cwd)), ["a.py"])

    def test_the_report_totals_and_the_weekly_rows_agree(self):
        rows = [{**claude(*calls), "session": str(i)} for i, calls in enumerate((
            (write(f"{APP}/a.py"), bash("git commit -am x")),
            (write(f"{SCRATCH}/click.mjs"), bash("git commit -am x")),
            (write("/work/hooks/count.py"), bash("git commit -am x")),
            (write(f"{APP}/a.py"), bash("npm test"), bash("git commit -am x"))))]
        checks, weeks = collect.checks_summary(rows), collect.session_cube(rows)
        self.assertEqual((checks["unchecked_ships"], checks["sessions_shipped"], checks["shipped_checked"], checks["sessions_with_edits"]), (1, 2, 1, 3))
        for total, week in (("unchecked_ships", "unchecked_ships"), ("sessions_with_edits", "edited"), ("agent_checked", "agent_checked")):
            self.assertEqual(checks[total], sum(w[week] for w in weeks), total)


if __name__ == "__main__":
    unittest.main()
