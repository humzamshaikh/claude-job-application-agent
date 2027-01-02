"""Checks that the website's links and commands match the plugin."""

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
HTML = (SITE / "index.html").read_text(encoding="utf-8")
README = (ROOT / "README.md").read_text(encoding="utf-8")
MARKETPLACE = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
PLUGIN = MARKETPLACE["plugins"][0]["name"]


class SiteTest(unittest.TestCase):
    def test_assets_exist(self):
        for asset in re.findall(r'(?:href|src)="(assets/[^"]+)"', HTML):
            with self.subTest(asset=asset):
                self.assertTrue((SITE / asset).is_file())

    def test_page_links_have_a_target(self):
        ids = set(re.findall(r'id="([^"]+)"', HTML))
        for target in re.findall(r'href="#([^"]+)"', HTML):
            with self.subTest(target=target):
                self.assertIn(target, ids)

    def test_install_commands_match_the_marketplace(self):
        install = f"claude plugin install {PLUGIN}@{MARKETPLACE['name']}"
        for name, text in (("site", HTML), ("README", README)):
            with self.subTest(page=name):
                self.assertIn(install, text)

    def test_skills_named_on_the_site_exist(self):
        skills = ROOT / MARKETPLACE["plugins"][0]["source"] / "skills"
        for skill in re.findall(rf"/{PLUGIN}:([\w-]+)", HTML + README):
            with self.subTest(skill=skill):
                self.assertTrue((skills / skill / "SKILL.md").is_file())


if __name__ == "__main__":
    unittest.main()
