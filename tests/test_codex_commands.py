"""Synthetic data only: a shell command Codex logged with an escape JSON does not allow is still read and counted."""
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


def call(kind, name, **fields):
    return {"timestamp": fake.iso(AT), "type": "response_item", "payload": {"type": kind, "name": name, **fields}}


def read(*calls):
    """The timeline of one Codex session that made these tool calls."""
    with tempfile.TemporaryDirectory() as home:
        folder = Path(home) / ".codex/sessions/2026/10/12"
        fake.codex_session(folder, "shell", [(AT, "Find the pattern and run the tests.")], extra=calls)
        return collect.codex(home, fake.CUTOFF).timeline["shell"]


class CodexCommandTests(unittest.TestCase):
    def test_a_js_escape_json_does_not_allow_is_read_and_the_command_counted(self):
        # exec_command takes JavaScript, where \s and \d are legal inside a string and JSON rejects them
        js = call("custom_tool_call", "exec_command", input=r'exec_command({cmd: "rg -n \"total\s+\d+\" src && npm test"})')
        self.assertIn(("check", "exec_command"), read(js))

    def test_the_same_escape_inside_a_command_list_is_read_too(self):
        listed = call("local_shell_call", "shell", action=r'{"command": ["bash", "-lc", "rg -n \"total\s+\d+\" src && npm test"]}')
        self.assertIn(("check", "shell"), read(listed))

    def test_a_line_break_typed_inside_a_js_string_is_read(self):
        js = call("custom_tool_call", "exec_command", input='exec_command({cmd: "cd app\nnpm test"})')
        self.assertIn(("check", "exec_command"), read(js))

    def test_text_json_allows_decodes_as_it_did(self):
        for text in ('npm test && git commit -m "fix: tabs\tand\nlines"', "café \U0001f600 \\ / \x08\x0c\r", "plain"):
            with self.subTest(text=text):
                for ascii_only in (True, False):
                    quoted = json.dumps(text, ensure_ascii=ascii_only)[1:-1]
                    self.assertEqual(collect.unescaped(quoted), text)

    def test_only_the_escapes_json_allows_are_decoded(self):
        self.assertEqual(collect.unescaped(r"a\s+\d\n\\s\"é\q"), "a\\s+\\d\n\\s\"é\\q")
        self.assertEqual(collect.unescaped(r"😀 \u12"), "\U0001f600 \\u12")


if __name__ == "__main__":
    unittest.main()
