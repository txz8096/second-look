import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / "plugins/second-look/skills/second-look/scripts/skill_sources.py"
spec = importlib.util.spec_from_file_location("skill_sources", SCRIPT)
skill_sources = importlib.util.module_from_spec(spec)
spec.loader.exec_module(skill_sources)

LOCK = {
    "animate": {"source": "emil/skills", "sourceType": "github", "skillPath": "skills/animate/SKILL.md",
                "skillFolderHash": "old-animate", "updatedAt": "2026-11-15T00:00:00Z"},
    "gestures": {"source": "emil/skills", "sourceType": "github", "skillPath": "skills/gestures/SKILL.md",
                 "skillFolderHash": "gestures-now", "updatedAt": "2026-11-15T00:00:00Z"},
    "gone": {"source": "emil/skills", "sourceType": "github", "skillPath": "skills/gone/SKILL.md",
             "skillFolderHash": "x", "updatedAt": "2026-11-15T00:00:00Z"},
    "resume": {"source": "yan/resume", "sourceType": "github", "skillPath": "SKILL.md",
               "skillFolderHash": "root-now", "installedAt": "2026-07-06T00:00:00Z"},
    "ckm:brand": {"source": "private/repo", "sourceType": "github", "skillPath": "skills/brand/SKILL.md",
                  "skillFolderHash": "y", "updatedAt": "2026-06-08T00:00:00Z"},
}

TREES = {
    "emil/skills": {"sha": "root", "truncated": False, "tree": [
        {"path": "skills", "type": "tree", "sha": "s"},
        {"path": "skills/animate", "type": "tree", "sha": "new-animate"},
        {"path": "skills/animate/SKILL.md", "type": "blob", "sha": "b"},
        {"path": "skills/gestures", "type": "tree", "sha": "gestures-now"}]},
    "yan/resume": {"sha": "root-now", "truncated": False, "tree": [{"path": "SKILL.md", "type": "blob", "sha": "c"}]},
}


def fake_github(path):
    """A stubbed GitHub: two repos answer, private/repo is unreachable."""
    if path.startswith("repos/private/repo/"):
        raise skill_sources.Unreachable("GitHub API: HTTP 404")
    for repo, tree in TREES.items():
        if path == "repos/%s/git/trees/HEAD?recursive=1" % repo:
            return tree
    if path == "repos/emil/skills/commits?per_page=1&path=skills/animate":
        return [{"commit": {"committer": {"date": "2026-12-10T08:00:00Z"}}}]
    raise AssertionError("unexpected request " + path)


def write_skill(folder, name, frontmatter_name=None):
    path = Path(folder) / name
    path.mkdir(parents=True)
    (path / "SKILL.md").write_text("---\nname: %s\n---\nbody\n" % (frontmatter_name or name))


class SkillSourcesTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.TemporaryDirectory()
        self.addCleanup(self.root.cleanup)
        folder = Path(self.root.name) / "skills"
        for name in ("animate", "gestures", "gone", "resume", "my-own"):
            write_skill(folder, name)
        write_skill(folder, "ckm-brand", "ckm:brand")
        (folder / "empty").mkdir()
        self.installed = skill_sources.inventory([folder])

    def test_each_installed_skill_gets_a_status(self):
        result = skill_sources.compare(LOCK, self.installed, fake_github)
        rows = {r["name"]: r for r in result["skills"]}
        self.assertEqual(rows["animate"], {"name": "animate", "source": "emil/skills", "installed": "2026-11-15",
                                           "status": "behind", "source_updated": "2026-12-10"})
        self.assertEqual(rows["gestures"]["status"], "same")
        self.assertEqual(rows["gone"]["status"], "missing")
        self.assertEqual(rows["resume"]["status"], "same")  # a skill at the repo's root
        self.assertEqual(rows["resume"]["installed"], "2026-07-06")
        self.assertEqual(rows["ckm:brand"]["status"], "unreachable")
        self.assertEqual(rows["ckm:brand"]["reason"], "GitHub API: HTTP 404")
        self.assertEqual(result["summary"], {"behind": 1, "same": 2, "missing": 1, "unreachable": 1})

    def test_skills_with_no_recorded_source_are_listed_apart(self):
        result = skill_sources.compare(LOCK, self.installed, fake_github)
        # ckm-brand's folder name differs from its lock name, and its frontmatter name matches
        self.assertEqual(result["no_source"], ["my-own"])

    def test_one_tree_request_per_repo(self):
        calls = []
        skill_sources.compare(LOCK, self.installed, lambda p: calls.append(p) or fake_github(p))
        self.assertEqual(sum("git/trees" in c for c in calls), 3)

    def test_a_truncated_tree_or_odd_source_is_unreachable_with_a_reason(self):
        lock = {"big": dict(LOCK["animate"], source="big/repo"),
                "local": {"source": "./here", "sourceType": "local", "skillFolderHash": "z"}}
        result = skill_sources.compare(lock, {}, lambda p: {"truncated": True, "tree": []})
        reasons = {r["name"]: r.get("reason") for r in result["skills"]}
        self.assertEqual(reasons, {"big": "repo tree too large to read in one request",
                                   "local": "source is not a GitHub repo"})

    def test_runs_without_gh_and_offline(self):
        # A scheduled run allows only Bash(python3 *): the script must work with python3 alone,
        # and a network failure is a reason, never a crash.
        home = Path(self.root.name) / "home"
        (home / ".agents").mkdir(parents=True)
        (home / ".agents/.skill-lock.json").write_text(json.dumps({"skills": {"animate": LOCK["animate"]}}))
        env = dict(os.environ, PATH="/nonexistent", HTTPS_PROXY="http://127.0.0.1:9", https_proxy="http://127.0.0.1:9")
        run = subprocess.run([sys.executable, str(SCRIPT), "--home", str(home)], capture_output=True, text=True,
                             env=env, timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr)
        out = json.loads(run.stdout)
        self.assertEqual(out["via"], "api")
        self.assertEqual(out["skills"][0]["status"], "unreachable")
        self.assertTrue(out["skills"][0]["reason"].startswith("GitHub API"))


if __name__ == "__main__":
    unittest.main()
