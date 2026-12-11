import contextlib
import datetime as dt
import io
import json
from pathlib import Path
import re
import shutil
import sys
import subprocess
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "plugins/second-look/skills/second-look/scripts"))
import schedule


class ScheduleTests(unittest.TestCase):
    def test_return_to_first_report_and_opt_in(self):
        with tempfile.TemporaryDirectory() as folder, patch.multiple(
            schedule, DIR=folder, STATE=str(Path(folder) / "schedule.json"),
            PROFILE=str(Path(folder) / "profile.md"),
        ), patch.object(schedule, "job_off"):
            def run(day, *args):
                date = dt.date.fromisoformat(day)
                with patch.object(schedule, "today", return_value=date), patch.object(sys, "argv", ["schedule.py", *args]):
                    with contextlib.redirect_stdout(io.StringIO()):
                        schedule.main()
                return schedule.status(schedule.load())["next_due"]

            self.assertIsNone(run("2026-11-01", "reviewed"))

            opt_in = ("set", "--days", "14", "--method", "app")
            self.assertEqual(run("2026-11-28", *opt_in), "2026-12-12")
            self.assertEqual(schedule.load()["last_review"], "2026-11-01")

            self.assertEqual(run("2026-12-01", *opt_in), "2026-12-12")
            self.assertEqual(run("2026-12-12", "reviewed"), "2026-12-26")


class ScheduledUpdateTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        root = Path(self.folder.name)
        self.skill = root / "skill"
        (self.skill / "scripts").mkdir(parents=True)
        (self.skill / "scripts" / "check_update.py").write_text("")
        self.revision(50)
        patcher = patch.multiple(schedule, SKILL=str(self.skill), DIR=str(root / "state"),
                                 STATE=str(root / "state" / "schedule.json"),
                                 JOB_SCRIPT=str(root / "state" / "schedule.py"))
        patcher.start()
        self.addCleanup(patcher.stop)

    def revision(self, n):
        (self.skill / "revision.json").write_text('{"revision": %d}' % n)

    def fake_run(self, check_result, install_ok=True, installed=51):
        calls = []
        def run(cmd, **kw):
            calls.append((cmd, kw))
            if cmd[1].endswith("check_update.py"):
                return subprocess.CompletedProcess(cmd, 0, stdout=check_result)
            if cmd[0] == "bash":
                if not install_ok:
                    raise subprocess.CalledProcessError(1, cmd)
                self.revision(installed)
            return subprocess.CompletedProcess(cmd, 0)
        return calls, run

    def test_installs_an_available_update_inside_the_job(self):
        calls, run = self.fake_run('{"status": "available", "revision": 51, "benefit": "x"}')
        out = io.StringIO()
        with patch.object(schedule.subprocess, "run", side_effect=run):
            self.assertEqual(schedule.update_skill(out), 51)
        installer = [c for c in calls if c[0][0] == "bash"][0]
        self.assertIn("--no-retention", installer[0])
        self.assertEqual(installer[1]["env"][schedule.IN_JOB], "1")
        self.assertIn("from revision 50 to 51", out.getvalue())

    def test_current_copy_is_left_alone(self):
        calls, run = self.fake_run('{"status": "current"}')
        with patch.object(schedule.subprocess, "run", side_effect=run):
            self.assertIsNone(schedule.update_skill(io.StringIO()))
        self.assertEqual(len(calls), 1)

    def test_failed_install_keeps_the_installed_copy(self):
        _, run = self.fake_run('{"status": "available", "revision": 51, "benefit": "x"}', install_ok=False)
        out = io.StringIO()
        with patch.object(schedule.subprocess, "run", side_effect=run):
            self.assertIsNone(schedule.update_skill(out))
        self.assertIn("reviewing with the installed copy", out.getvalue())

    def test_review_runs_after_the_update_even_when_it_fails(self):
        order = []
        with patch.object(schedule, "update_skill", side_effect=lambda out, dry=False: order.append("update")), \
             patch.object(schedule.subprocess, "run",
                          side_effect=lambda cmd, **kw: order.append("review") or subprocess.CompletedProcess(cmd, 1)), \
             patch.object(schedule, "notify"):
            schedule.run_headless({"agent": "claude", "agent_path": "claude"}, False)
        self.assertEqual(order, ["update", "review"])

    def test_refresh_inside_the_job_does_not_reload_it(self):
        with patch.dict(schedule.os.environ, {schedule.IN_JOB: "1"}), \
             patch.object(schedule, "job_on") as job_on, \
             patch.object(sys, "argv", ["schedule.py", "refresh"]):
            schedule.save(dict(schedule.load(), enabled=True, method="headless"))
            schedule.main()
        job_on.assert_not_called()


class LaunchCommandTests(unittest.TestCase):
    """Pins how the background job starts each app, so a flag a CLI drops fails here first."""

    def setUp(self):
        patcher = patch.multiple(schedule, DIR="/home/u/.second-look", SKILL="/home/u/.agents/skills/second-look")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_claude_launch_command(self):
        self.assertEqual(schedule.agent_command("claude", "/bin/claude"), [
            "/bin/claude", "-p", schedule.HEADLESS_PROMPT, "--permission-mode", "acceptEdits",
            "--allowedTools", "Read Glob Grep Write Edit Bash(python3 *) WebSearch WebFetch",
            "--settings", '{"disableAllHooks":true}',
            "--add-dir", "/home/u/.second-look", "/home/u/.agents/skills/second-look"])

    def test_claude_review_runs_without_the_users_hooks(self):
        # The user's hooks (SessionStart, Stop, notifiers) fire in `claude -p` too and can stall an unattended run
        cmd = schedule.agent_command("claude", "/bin/claude")
        settings = json.loads(cmd[cmd.index("--settings") + 1])
        self.assertIs(settings.get("disableAllHooks"), True)
        # The review's session stays saved so the user can find it (decided 2026-12-10)
        self.assertNotIn("--no-session-persistence", cmd)

    def test_codex_launch_command(self):
        self.assertEqual(schedule.agent_command("codex", "/bin/codex"), [
            "/bin/codex", "exec", "--sandbox", "workspace-write", "--skip-git-repo-check",
            "-C", "/home/u/.second-look", schedule.HEADLESS_PROMPT])

    def test_headless_prompt_ends_without_a_question(self):
        # the closing message only reaches the run log, so a question there goes unanswered
        self.assertIn("don't ask questions, and end without one", schedule.HEADLESS_PROMPT)

    def help_for(self, agent, *args):
        """The installed CLI's answer to --help, or skip the test when the CLI isn't installed."""
        path = shutil.which(agent)
        if not path:
            self.skipTest("%s isn't installed" % agent)
        try:
            return subprocess.run([path, *args, "--help"], capture_output=True, text=True, timeout=60)
        except (OSError, subprocess.TimeoutExpired) as e:
            self.skipTest("%s --help didn't run: %s" % (agent, e))

    def test_installed_codex_accepts_the_launch_flags(self):
        # codex rejects an unknown flag or value even when --help follows it
        flags = schedule.agent_command("codex", "codex")[1:-1]
        result = self.help_for("codex", *flags)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_installed_claude_lists_the_launch_flags(self):
        cmd = schedule.agent_command("claude", "claude")
        text = self.help_for("claude").stdout
        self.assertIn("--settings", cmd)
        for flag in [arg for arg in cmd if arg.startswith("-")] + ["acceptEdits"]:
            self.assertRegex(text, r"(?<![\w-])%s(?![\w-])" % re.escape(flag), "claude --help no longer lists " + flag)
