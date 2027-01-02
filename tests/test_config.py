import json
import unittest

from shortlist import UserError, config

from tests import PLUGIN
from tests.helpers import cfg, settings


class ConfigTest(unittest.TestCase):
    def problem(self, text):
        with self.assertRaises(UserError) as caught:
            config.parse(text)
        return str(caught.exception)

    def test_template_is_valid(self):
        text = (PLUGIN / "templates" / "config.json").read_text(encoding="utf-8")
        self.assertIsNone(config.parse(text)["candidate"]["grad"])

    def test_defaults_are_filled_in(self):
        made = cfg()
        self.assertEqual(made["window_days"], 7)
        self.assertEqual(made["candidate"]["grad"], (2027, 5))
        self.assertIsNone(made["locations_during_school"])

    def test_each_problem_names_its_key(self):
        data = settings(
            candidate__graduation="June 2027",
            candidate__degree="bachelors",
            locations__states=["Texas"],
            job_types=["contract"],
        )
        said = self.problem(json.dumps(data))
        for key in ("candidate.graduation", "candidate.degree", "locations.states", "job_types"):
            self.assertIn(key, said)

    def test_unknown_key_wrong_type_and_missing_key(self):
        data = settings(colour="blue", candidate__needs_sponsorship="no")
        del data["roles"]
        said = self.problem(json.dumps(data))
        self.assertIn('"colour" is not a setting', said)
        self.assertIn('"candidate.needs_sponsorship" should be true or false', said)
        self.assertIn('"roles.include" is missing', said)

    def test_broken_json_and_watch_entries(self):
        self.assertIn("not valid JSON", self.problem("{"))
        watch = [{"company": "Example", "board": "taleo", "token": "x"}]
        self.assertIn("watch #1.board", self.problem(json.dumps(settings(watch=watch))))


if __name__ == "__main__":
    unittest.main()
