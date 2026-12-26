"""Synthetic data only: a commit whose only untested change is a version number isn't an untested ship.

Each case goes through the app's own log, like tests/test_untested_ships.py."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from test_untested_ships import APP, bash, claude, codex, shell, write

COMMIT = "git add -A && git commit -m 'Change it'"
BUMP = ('"version": "0.5.0"', '"version": "0.6.0"')


def change(name, old, new):
    return "Edit", {"file_path": f"{APP}/{name}", "old_string": old, "new_string": new}


def patch(name, *lines):
    return {"type": "custom_tool_call", "name": "apply_patch",
            "input": "\n".join(["*** Begin Patch", f"*** Update File: {name}", "@@", *lines, "*** End Patch"])}


def names(row):
    return [s["unchecked_edits"] for s in row["unchecked_samples"]]


class VersionBumps(unittest.TestCase):
    def assertBump(self, row):
        self.assertEqual((row["unchecked_ships"], names(row)), (0, []))
        self.assertTrue(row["edited"] and row["shipped"])      # it is still a change, and still a ship

    def test_a_version_bump_alone_is_not_an_untested_ship(self):
        toml = ('version = "0.5.0"', 'version = "0.6.0rc1"  # next')
        for name, edit in (("package.json", BUMP), (".claude-plugin/plugin.json", BUMP), ("pyproject.toml", toml), ("Cargo.toml", toml),
                           ("package-lock.json", tuple(f'"name": "app",\n  {line},' for line in BUMP)),
                           ("src/_version.py", ('__version__ = "0.5.0"', '__version__ = "0.6.0"'))):
            with self.subTest(name):
                self.assertBump(claude(change(name, *edit), bash(COMMIT)))
        self.assertBump(claude(write(f"{APP}/revision.json", '{"revision": 7, "benefit": "Faster."}'), bash(COMMIT)))
        self.assertBump(claude(write(f"{APP}/VERSION", "0.6.0"), bash(COMMIT)))
        self.assertBump(claude(change("package.json", *BUMP), "ship it"))

    def test_a_bump_made_in_the_shell_or_in_codex(self):
        sed = "sed -i '' 's/\"version\": \"0.5.0\"/\"version\": \"0.6.0\"/' package.json"
        script = "python3 - <<'E'\nfor p in ['package.json', 'plugin.json']:\n    s = open(p).read()\n" \
                 "    open(p, 'w').write(s.replace('\"version\": \"0.5.0\"', '\"version\": \"0.6.0\"'))\nE"
        regex = "python3 - <<'E'\nimport re\np='package-lock.json'; s=open(p).read()\n" \
                "s=re.sub(r'\"version\": \"0\\.5\\.0\"','\"version\": \"0.6.0\"',s,count=2,flags=re.M)\nopen(p,'w').write(s)\nE"
        for command in (sed, script, regex):
            with self.subTest(command):
                self.assertBump(claude(bash(command), bash(COMMIT)))
                self.assertBump(codex(shell(command), shell(COMMIT)))
        self.assertBump(codex(patch("package.json", '-  "version": "0.5.0",', '+  "version": "0.6.0",', '   "scripts": {'), shell(COMMIT)))

    def test_a_bump_after_the_tests_leaves_the_tested_code_tested(self):
        self.assertBump(claude(write(f"{APP}/a.py"), bash("pytest -q"), change("package.json", *BUMP), bash(COMMIT)))

    def test_untested_code_beside_a_bump_still_counts_and_is_the_only_file_named(self):
        row = claude(write(f"{APP}/a.py"), change("package.json", *BUMP), bash(COMMIT))
        self.assertEqual(names(row), [["a.py"]])

    def test_another_change_to_the_same_files_still_counts(self):
        for call in (change("package.json", '"react": "18.0.0"', '"react": "19.0.0"'),
                     change("package.json", BUMP[0], BUMP[1] + ',\n  "scripts": {"test": "jest"}'),
                     write(f"{APP}/package.json", '{"version": "0.6.0", "dependencies": {"react": "19"}}'),
                     bash("sed -i '' 's/jest/vitest/' package.json")):
            with self.subTest(call):
                self.assertEqual(names(claude(call, bash(COMMIT))), [["package.json"]])
        row = codex(patch("package.json", '   "version": "0.5.0",', '-  "main": "a.js"', '+  "main": "b.js"'), shell(COMMIT))
        self.assertEqual(names(row), [["package.json"]])

    def test_a_dependency_version_is_not_the_projects(self):
        for call in (change("package.json", "18.0.0", "19.0.0"),
                     change("package-lock.json", '"version": "4.17.20"', '"version": "5.0.0"'),
                     change("Cargo.toml", '[dependencies.serde]\nversion = "1.0"', '[dependencies.serde]\nversion = "2.0"'),
                     change("Cargo.lock", 'name = "serde"\nversion = "1.0.1"', 'name = "serde"\nversion = "2.0.0"'),
                     bash("sed -i '' 's/serde = { version = \"1.0\"/serde = { version = \"2.0\"/' Cargo.toml")):
            with self.subTest(call):
                self.assertEqual(claude(call, bash(COMMIT))["unchecked_ships"], 1)

    def test_a_command_that_sets_more_than_the_version_still_counts(self):
        script = "python3 - <<'E'\nimport json\nd = json.load(open('package.json'))\nd['version'] = '0.6.0'\n{}json.dump(d, open('package.json', 'w'))\nE"
        self.assertBump(claude(bash(script.format("")), bash(COMMIT)))
        for command in (script.format("d['overrides'] = {}\n"),
                        "sed -i '' -e 's/\"version\": \"1.0.0\"/\"version\": \"1.1.0\"/' -e 's/18.0.0/19.0.0/' package.json",
                        "cat > pyproject.toml <<'E'\n[project]\nversion = \"1\"\n[tool.pytest]\nx = 1\nE"):
            with self.subTest(command):
                self.assertEqual(claude(bash(command), bash(COMMIT))["unchecked_ships"], 1)

    def test_real_code_in_a_version_module_still_counts(self):
        row = claude(change("_version.py", "return a", "return b"), bash(COMMIT))
        self.assertEqual(names(row), [["_version.py"]])

    def test_a_code_file_that_mentions_a_version_still_counts(self):
        self.assertEqual(names(claude(change("app.py", *BUMP), bash(COMMIT))), [["app.py"]])

    def test_checking_is_measured_as_before(self):
        row = claude(write(f"{APP}/a.py"), bash("pytest -q"), change("package.json", *BUMP), bash(COMMIT))
        self.assertFalse(row["agent_checked"])      # the check still has to come after the last edit


if __name__ == "__main__":
    unittest.main()
