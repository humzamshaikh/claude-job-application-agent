"""The commands as a person's Claude runs them, without the network."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.helpers import FIXTURES, SCRIPT, settings


class CommandTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name) / "my job search"

    def run_it(self, *args, want=0, **kw):
        env = {k: v for k, v in os.environ.items() if k != "JOB_SEARCH_HOME"}
        command = [sys.executable, str(SCRIPT), *args, "--home", str(self.home)]
        done = subprocess.run(
            command, capture_output=True, text=True, encoding="utf-8", env=env, **kw
        )
        self.assertEqual(done.returncode, want, done.stdout + done.stderr)
        self.assertNotIn("Traceback", done.stderr)
        return done.stdout + done.stderr

    def test_init_never_overwrites(self):
        self.run_it("init")
        answers = self.home / "answers.md"
        answers.write_text("mine")
        self.assertIn("left alone", self.run_it("init"))
        self.assertEqual(answers.read_text(), "mine")

    def test_doctor(self):
        self.assertIn("No settings found", self.run_it("doctor", "--offline", want=1))
        self.run_it("init")
        self.assertIn("still has REPLACE", self.run_it("doctor", "--offline", want=1))
        (self.home / "config.json").write_text(json.dumps(settings()))
        (self.home / "answers.md").write_text("done")
        for name, saved in (("facts.md", "facts.md"), ("base.md", "resume.md")):
            (self.home / "resume" / name).write_text((FIXTURES / saved).read_text())
        self.assertIn("Everything works", self.run_it("doctor", "--offline"))

    def test_check_resume(self):
        self.run_it("init")
        (self.home / "resume" / "facts.md").write_text((FIXTURES / "facts.md").read_text())
        self.assertIn("OK", self.run_it("check-resume", str(FIXTURES / "resume.md")))
        bad = self.home / "bad.md"
        bad.write_text((FIXTURES / "resume.md").read_text().replace("40%", "90%"))
        self.assertIn("90%", self.run_it("check-resume", str(bad), want=1))
        self.assertIn("Problem:", self.run_it("render", str(bad), want=1))

    def test_pick_and_log(self):
        job = dict(n=1, company="../Acme", title="Dev/Ops", url="https://x.com/1", kind="full-time")
        job.update(locations=["Remote"], source="Test", unsure=[], notes=[], text="Python")
        (self.home / "digests").mkdir(parents=True)
        (self.home / "digests" / "2027-01-04.json").write_text(json.dumps({"jobs": [job]}))
        said = self.run_it("pick", "1")
        self.assertIn(str(Path("resume") / "Acme" / "Dev-Ops.md"), said)  # stays in the folder
        self.assertIn("Logged", self.run_it("log", "1", "--resume", "a.pdf"))
        self.assertIn("already in the tracker", self.run_it("log", "1", want=1))
        self.assertIn("OA", self.run_it("status", "../acme", "OA"))


if __name__ == "__main__":
    unittest.main()
