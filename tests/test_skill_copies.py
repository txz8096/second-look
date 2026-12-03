import importlib.util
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


if __name__ == "__main__":
    unittest.main()
