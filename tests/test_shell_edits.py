"""Synthetic data only: code changed by a shell command is an edit, whichever tool made it.

Each case goes through the app's own log, like tests/test_untested_ships.py."""
import json
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from test_report_data import collect
from test_untested_ships import APP, SCRATCH, bash, claude, codex, shell, write

COMMIT = bash("git add -A && git commit -m 'Change it'")
HEREDOC = "python3 - <<'EOF'\n{}\nEOF"


def names(row):
    return [s["unchecked_edits"] for s in row["unchecked_samples"]]


class ShellEdits(unittest.TestCase):
    def assertEdits(self, command, *files, cwd=APP):
        """The files one command changed, read from the untested commit that follows, in both apps."""
        for app, row in (("claude_code", claude(bash(command), COMMIT, cwd=cwd)),
                         ("codex", codex(shell(command), shell("git add -A && git commit -m 'Change it'"), cwd=cwd))):
            with self.subTest(app=app, command=command):
                self.assertEqual(row["edited"], bool(files))
                self.assertEqual(row["shipped"], bool(files))
                self.assertEqual(names(row), [sorted(files)] if files else [])

    def test_commands_that_change_a_file_in_place(self):
        self.assertEdits("sed -i '' 's/a.b/c/' src/app.css", "app.css")
        self.assertEdits("sed -i.bak -e 's/a/b/' -e 's/c/d/' a.ts b.ts", "a.ts", "b.ts")
        self.assertEdits("perl -0pi -e 's/a/b/g' index.html", "index.html")
        self.assertEdits("for f in a.html b.html; do sed -i '' 's/a/b/' \"$f\"; done", "a.html", "b.html")
        self.assertEdits("cd src && sed -i '' 's/a/b/' app.py && echo done", "app.py")

    def test_text_written_to_a_file(self):
        self.assertEdits("cat > src/new.ts <<'EOF'\nexport const a = 1\nEOF", "new.ts")
        self.assertEdits("cat <<'EOF' > src/new.ts\nexport const a = 1\nEOF", "new.ts")
        self.assertEdits("echo 'a {}' >> site.css", "site.css")
        self.assertEdits("tee app.py <<'EOF' >/dev/null\nx = 1\nEOF", "app.py")

    def test_a_script_that_writes_a_file(self):
        for body in ("p='src/a.py'\ns=open(p).read()\nopen(p,'w').write(s.replace('x','y'))",
                     "from pathlib import Path\np = Path('src/a.py')\np.write_text(p.read_text().replace('x', 'y'))",
                     "import os\nroot='src'\nwith open(os.path.join(root, 'a.py'), 'w') as f:\n    f.write('x')",
                     "root='src'\nopen(f'{root}/a.py', mode='w').write('x')",
                     "def change(path):\n    s = open(path).read()\n    open(path, 'w').write(s)\nchange('src/a.py')"):
            self.assertEdits(HEREDOC.format(body), "a.py")
        self.assertEdits(HEREDOC.format("for p in ['a.html', 'b.html']:\n    open(p, 'w').write('x')"), "a.html", "b.html")
        self.assertEdits(HEREDOC.format("for p in 'a.html b.html'.split():\n    open(p, 'w').write('x')"), "a.html", "b.html")
        self.assertEdits(HEREDOC.format("p='a.html'\ns=open(p).read()\nopen(p,'w').write(s)\np='b.html'\ns=open(p).read()\nopen(p,'w').write(s)"),
                         "a.html", "b.html")
        self.assertEdits(HEREDOC.format("p='a.py'\nnew=\"\"\"\np='b.py'\nopen('c.py','w')\n\"\"\"\nopen(p,'w').write(new)"), "a.py")
        self.assertEdits(HEREDOC.format("def put(p):\n    open(p,'w').write('claude.ai')\nput('a.html')\nsee('usage.long_share')"), "a.html")
        self.assertEdits(HEREDOC.format("import json\nd = json.load(open('a.json'))\njson.dump(d, open('a.json', 'w'))"), "a.json")
        self.assertEdits("python3 -c \"open('a.py','w').write('x')\"", "a.py")
        self.assertEdits("node -e \"require('fs').writeFileSync('a.json', '{}')\"", "a.json")

    def test_commands_that_only_read_or_mention_a_write(self):
        self.assertEdits("sed -n '1,20p' src/app.py")
        self.assertEdits("cat src/app.py | head -5")
        self.assertEdits("grep -n \"open(p, 'w')\" src/app.py")
        self.assertEdits("grep -rn 'sed -i' scripts/a.sh")
        self.assertEdits("npm test > out.html 2>&1")
        self.assertEdits(HEREDOC.format("print(open('src/a.py').read())"))
        self.assertEdits("git commit -m \"Use sed -i on app.py\n\ncat > a.py\"")

    def test_prose_settings_media_and_scratch_do_not_count(self):
        self.assertEdits("sed -i '' 's/a/b/' README.md")
        self.assertEdits("cat > /Users/pat/.claude/settings.json <<'EOF'\n{}\nEOF")
        self.assertEdits(HEREDOC.format("open('notes.md','w').write('x')"))
        self.assertEdits(HEREDOC.format("open('shot.png','wb').write(b'x')"))
        self.assertEdits(f"cat > {SCRATCH}/try.py <<'EOF'\nopen('src/a.py','w').write('x')\nEOF")
        self.assertEdits(f"cd {SCRATCH} && cat > try.py <<'EOF'\nx = 1\nEOF")
        self.assertEdits(f"S={SCRATCH}; cat > $S/try.py <<'EOF'\nx = 1\nEOF")

    def test_a_check_counts_only_when_it_ran_after_the_edit(self):
        edit = "sed -i '' 's/a/b/' app.py"
        after = claude(bash(f"{edit} && pytest -q && git commit -am 'Change it'"))
        self.assertTrue(after["agent_checked"])
        self.assertTrue(after["shipped"])
        self.assertEqual(names(after), [])
        before = claude(bash(f"pytest -q && {edit} && git commit -am 'Change it'"))
        self.assertFalse(before["agent_checked"])
        self.assertEqual(names(before), [["app.py"]])
        late = claude(write(f"{APP}/b.py"), bash("pytest -q"), bash(f"git commit -am 'Change b'; {edit}"))
        self.assertFalse(late["agent_checked"])
        self.assertEqual(names(late), [])

    def test_the_edit_itself_is_not_the_check(self):
        self.assertFalse(claude(bash("perl -pi -e 's/a/b/' check_report.py"))["agent_checked"])
        skill = "<command-name>/verify</command-name>"
        self.assertFalse(claude(skill, bash(HEREDOC.format("open('a.py','w').write('x')")))["agent_checked"])

    def test_a_write_is_not_a_lookup(self):
        for command in ("sed -i '' 's/a/b/' app.py", "cat > app.py <<'EOF'\nx\nEOF", "echo a >> notes.md"):
            with self.subTest(command):
                self.assertFalse(collect.is_lookup("Bash", command, shell=True))
                self.assertEqual(claude(bash(command))["reads"], 0)
        self.assertTrue(collect.is_lookup("Bash", "sed -n 1,5p app.py", shell=True))

    def test_a_commit_in_another_repository_does_not_ship_it(self):
        row = claude(bash("cd /work/other && sed -i '' 's/a/b/' a.py"), bash("cd /work/app && git commit -am 'x'"))
        self.assertTrue(row["edited"])
        self.assertFalse(row["shipped"])

    def test_long_commands_stay_fast(self):
        for command in (HEREDOC.format("x = '" + "a(" * 60000 + "'\nopen('a.py','w').write(x)"),
                        "cat > a.py <<'EOF'\n" + "p = 'x'\n" * 20000 + "EOF", "echo " + "'a' " * 30000 + "> a.py"):
            start = time.time()
            self.assertTrue(claude(bash(command))["edited"])
            self.assertLess(time.time() - start, 3)


if __name__ == "__main__":
    unittest.main()
