import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "plugins/second-look/skills/second-look/scripts/skill_copies.py"
spec = importlib.util.spec_from_file_location("skill_copies", SCRIPT)
skill_copies = importlib.util.module_from_spec(spec)
spec.loader.exec_module(skill_copies)


def skill(folder, name, text, extra=None):
    path = Path(folder) / name
    (path / "references").mkdir(parents=True)
    (path / "SKILL.md").write_text(text)
    if extra:
        (path / "references" / "notes.md").write_text(extra)
    return path


class SkillCopiesTests(unittest.TestCase):
    def test_only_copies_with_different_contents_are_reported(self):
        with tempfile.TemporaryDirectory() as root:
            a, b, c = (Path(root) / n for n in ("claude", "agents", "grok"))
            for folder in (a, b, c):
                folder.mkdir()
            skill(a, "same", "one", "notes")
            skill(b, "same", "one", "notes")
            (b / "same" / ".DS_Store").write_text("finder")
            skill(a, "drifted", "one", "old notes")
            skill(b, "drifted", "one", "new notes")
            os.symlink(skill(b, "shared", "one"), a / "shared")
            skill(c, "alone", "one")
            result = skill_copies.compare([a, b, c, Path(root) / "missing"])
        self.assertEqual(result["linked"], ["shared"])
        self.assertEqual(result["same"], ["same"])
        self.assertEqual([d["name"] for d in result["differ"]], ["drifted"])
        self.assertEqual(result["differ"][0]["files"], ["references/notes.md"])
        self.assertEqual(len(result["differ"][0]["copies"]), 2)

    def test_a_file_missing_from_one_copy_counts_as_a_difference(self):
        with tempfile.TemporaryDirectory() as root:
            a, b = Path(root) / "a", Path(root) / "b"
            a.mkdir(); b.mkdir()
            skill(a, "x", "one", "notes")
            skill(b, "x", "one")
            result = skill_copies.compare([a, b])
        self.assertEqual(result["differ"][0]["files"], ["references/notes.md"])

    def test_a_folder_without_skill_md_names_its_working_copies(self):
        with tempfile.TemporaryDirectory() as root:
            a, b = Path(root) / "a", Path(root) / "b"
            a.mkdir(); b.mkdir()
            (a / "slides" / "scripts").mkdir(parents=True)
            (a / "orphan").mkdir()
            skill(b, "orphan-twin", "one")
            plugin = skill(Path(root) / "plugin" / "skills", "slides", "one")
            result = skill_copies.compare([a, b], plugins={"slides": [str(plugin)]})
        self.assertEqual(result["differ"], [])
        missing = {m["name"]: m["working"] for m in result["no_skill_md"]}
        self.assertEqual(missing["slides"], [str(plugin)])
        self.assertEqual(missing["orphan"], [])

    def test_only_enabled_plugins_count_as_working_copies(self):
        with tempfile.TemporaryDirectory() as home:
            plugins = Path(home) / ".claude" / "plugins"
            installs = {}
            for name in ("on", "off"):
                path = plugins / "cache" / name
                skill(path / "skills", f"{name}-skill", "one")
                installs[f"{name}@market"] = [{"installPath": str(path)}]
            (plugins / "installed_plugins.json").write_text(json.dumps({"version": 2, "plugins": installs}))
            (Path(home) / ".claude" / "settings.json").write_text(json.dumps({"enabledPlugins": {"off@market": False}}))
            self.assertEqual(sorted(skill_copies.plugin_skills(home)), ["on-skill"])


if __name__ == "__main__":
    unittest.main()
