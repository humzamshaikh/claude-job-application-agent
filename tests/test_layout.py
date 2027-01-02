"""Checks on the plugin's files that `claude plugin validate` doesn't make."""

import json
import re
import unittest
from pathlib import Path

from shortlist import __version__

ROOT = Path(__file__).resolve().parent.parent
MARKETPLACE = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
ENTRY = MARKETPLACE["plugins"][0]
PLUGIN = ROOT / ENTRY["source"]
MANIFEST = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
SKILLS = ("setup", "digest", "apply")
MAX_SKILL_LINES = 150


class LayoutTest(unittest.TestCase):
    def test_marketplace_and_manifest_names_match(self):
        # People install by the entry name; skills are prefixed with the manifest name.
        self.assertEqual(ENTRY["name"], MANIFEST["name"])
        self.assertEqual(PLUGIN.name, MANIFEST["name"])

    def test_version_is_set_in_one_place(self):
        self.assertRegex(MANIFEST["version"], r"^\d+\.\d+\.\d+$")
        self.assertNotIn("version", ENTRY)

    def test_script_reports_the_same_version(self):
        self.assertEqual(__version__, MANIFEST["version"])

    def test_no_top_level_bin(self):
        # claude.ai and Cowork refuse a plugin that has one.
        self.assertFalse((PLUGIN / "bin").exists())

    def test_expected_skills(self):
        found = sorted(p.parent.name for p in PLUGIN.glob("skills/*/SKILL.md"))
        self.assertEqual(found, sorted(SKILLS))

    def test_skills_are_short_and_named_after_their_folder(self):
        for skill in SKILLS:
            with self.subTest(skill=skill):
                text = (PLUGIN / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
                front = re.match(r"---\n(.*?)\n---\n", text, re.S)
                self.assertIsNotNone(front, "frontmatter must start on the first line")
                self.assertIn(f"name: {skill}\n", front.group(1) + "\n")
                self.assertRegex(front.group(1), r"(?m)^description: \S")
                self.assertLessEqual(len(text.splitlines()), MAX_SKILL_LINES)


if __name__ == "__main__":
    unittest.main()
