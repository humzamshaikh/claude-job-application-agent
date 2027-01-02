import unittest

from shortlist import filters

from tests.helpers import cfg, job


def outcome(made, settings=None):
    result = filters.check(made, settings or cfg())
    return "fail" if result.failed else "unsure" if result.unsure else "pass"


class Table(unittest.TestCase):
    """Each row: the words in a posting, and what must happen to it."""

    def rows(self, rows, make, settings=None):
        for given, want in rows:
            with self.subTest(given):
                self.assertEqual(outcome(make(given), settings), want)

    def test_titles(self):
        self.rows(
            [
                ("Director, Software Engineering", "fail"),
                ("VP Software Engineering", "fail"),
                ("Principal Software Engineer", "fail"),
                ("Senior Software Engineer", "fail"),
                ("Staff Software Engineer", "fail"),
                ("Member of Technical Staff", "unsure"),
                ("Member of Technical Staff, New Grad", "unsure"),
                ("Software Engineer II", "unsure"),
                ("Software Engineer II, New Grad", "unsure"),
                ("Lead Backend Developer", "unsure"),
                ("Software Engineer, Lead Generation", "unsure"),
                ("Senior Software Engineer, New Grad", "unsure"),
                ("Staff Software Engineer, Entry Level", "unsure"),
                ("Junior Software Engineer, Director Tools", "unsure"),
                ("Software Engineer Intern, Principal Team", "unsure"),
                ("Software Engineer, Hardware Platforms", "unsure"),
                ("Mechanical Engineer", "fail"),
                ("Job Developer", "fail"),
                ("Business Developer", "fail"),
                ("Junior Java Developer", "unsure"),
                ("Software Intern", "unsure"),
                ("Software Engineer, New Grad", "pass"),
                ("Full-Stack Engineer", "pass"),
                ("Front End Developer", "pass"),
                ("Software Development Engineer", "pass"),
                ("SWE Intern", "pass"),
            ],
            lambda t: job(title=t),
        )

    def test_role_lead_developer(self):
        settings = cfg(roles__include=["software engineer", "developer"])
        self.assertEqual(outcome(job(title="Lead Developer"), settings), "unsure")

    def test_experience(self):
        self.rows(
            [
                ("8+ years of experience required", "fail"),
                ("Minimum of 5 years of professional experience.", "fail"),
                ("Bachelor's or 4 years of equivalent work experience", "unsure"),
                ("5+ years of experience. New grads welcome", "unsure"),
                ("at least two years of experience", "unsure"),
                ("5+ years of Python", "unsure"),
                ("4 year degree or equivalent experience", "pass"),
                ("3+ years experience preferred", "pass"),
                ("1-3 years of experience", "pass"),
                ("0-1 years of experience", "pass"),
                ("Our team has over 10 years of experience", "pass"),
                ("We have spent 12 years building software", "pass"),
                ("Preferred qualifications\n5+ years of experience with Go", "pass"),
                ("Preferred qualifications\nGo\nRequirements\n5+ years of experience", "fail"),
            ],
            lambda t: job(text=t),
        )

    def test_degree(self):
        self.rows(
            [
                ("Master's degree preferred, Python required", "unsure"),
                ("PhD required.", "fail"),
                ("Bachelor's required, Master's a plus", "pass"),
            ],
            lambda t: job(text=t),
        )
        self.assertEqual(outcome(job(degrees=["Master's", "PhD"])), "fail")
        self.assertEqual(outcome(job(degrees=["Bachelor's", "Master's"])), "pass")
        self.assertEqual(
            outcome(job(degrees=["Master's"]), cfg(candidate__degree="master")), "pass"
        )

    def test_locations(self):
        self.rows(
            [
                (["London, UK", "New York, NY"], "pass"),
                (["London, UK", "Remote"], "unsure"),
                (["Indianapolis, IN"], "pass"),
                (["Paris, TX"], "pass"),
                (["San Jose, Costa Rica"], "fail"),
                (["Toronto, ON, CA"], "fail"),
                (["Toronto, CA"], "fail"),
                (["Bengaluru, IN"], "fail"),
                (["Remote in Canada"], "fail"),
                (["Remote - Canada"], "fail"),
                (["Remote - US or Canada"], "pass"),
                (["Remote"], "pass"),
                (["Remote in USA"], "pass"),
                (["Springfield"], "unsure"),
                ([], "pass"),
                (["United States"], "pass"),
                (["3 Locations"], "pass"),
                (["California - Sacramento"], "pass"),
                (["Palo Alto"], "pass"),
                (["SF"], "pass"),
                (["LA"], "pass"),
                (["Boise, ID"], "fail"),
                (["Portland, ME"], "fail"),
                (["Albuquerque, New Mexico"], "fail"),
                (["Mexico City"], "fail"),
            ],
            lambda where: job(locations=where),
        )

    def test_place_settings(self):
        wa = cfg(locations={"remote_us": False, "states": ["WA"]})
        self.assertEqual(outcome(job(locations=["Vancouver, WA"]), wa), "pass")
        self.assertEqual(outcome(job(locations=["Vancouver, BC"]), wa), "fail")
        self.assertEqual(outcome(job(locations=["Remote"]), wa), "fail")
        city = cfg(locations={"remote_us": False, "cities": ["Portland, OR"]})
        self.assertEqual(outcome(job(locations=["Portland, OR"]), city), "pass")
        self.assertEqual(outcome(job(locations=["Portland, ME"]), city), "fail")
        most = cfg(locations={"anywhere_us": True, "exclude": ["Texas"]})
        self.assertEqual(outcome(job(locations=["Boise, ID"]), most), "pass")
        self.assertEqual(outcome(job(locations=["Austin, TX"]), most), "fail")
        self.assertEqual(
            outcome(job(title="Software Engineer (Canada)", locations=["Remote"])), "fail"
        )

    def test_places_during_school(self):
        settings = cfg(locations_during_school={"remote_us": False, "cities": ["Denver"]})
        spring = job(title="Software Engineer Intern", terms=["Spring 2027"])
        self.assertEqual(outcome(dict(spring), settings), "fail")
        self.assertEqual(outcome(dict(spring, locations=["Denver, CO"]), settings), "pass")
        summer = job(title="Software Engineer Intern", terms=["Summer 2027"])
        self.assertEqual(outcome(summer, settings), "pass")

    def test_graduation(self):
        self.rows(
            [
                ("Open to 2027 graduates.", "pass"),
                ("Graduating between December 2026 and June 2027.", "pass"),
                ("Graduating Spring 2027.", "pass"),
                ("Must graduate between December 2027 and June 2028.", "unsure"),
                ("Must be graduating in 2030.", "fail"),
                ("Our founders graduated in 2021.", "pass"),
            ],
            lambda t: job(text=t),
        )
        self.assertEqual(
            outcome(job(text="Must be graduating in 2030."), cfg(candidate__graduation=None)),
            "pass",
        )

    def test_excluded_words_are_whole_words(self):
        self.assertEqual(outcome(job("Salesforce Software Engineer")), "pass")
        self.assertEqual(outcome(job("Junior Salesforce Developer")), "unsure")
        self.assertEqual(outcome(job("Sales Associate")), "fail")

    def test_store_front_end_is_unsure(self):
        self.assertEqual(outcome(job("Front End Entry Level")), "unsure")
        self.assertEqual(outcome(job("Front End Engineer")), "pass")

    def test_current_student_wanted_after_graduating(self):
        posting = job("Software Engineer Intern", "You are currently pursuing a degree.")
        self.assertIn(
            "current student",
            str(filters.check(posting, cfg(candidate__graduation="2020-05")).unsure),
        )
        later = filters.check(posting, cfg(candidate__graduation="2099-05"))
        self.assertNotIn("current student", str(later.unsure))

    def test_unstated_clearance_never_drops_a_job(self):
        secret = job(text="Must hold a current Secret clearance.")
        self.assertEqual(outcome(secret, cfg(candidate__has_clearance=None)), "unsure")

    def test_clearance_and_citizenship(self):
        secret = job(text="Must hold a current Secret clearance.")
        self.assertEqual(outcome(dict(secret)), "fail")
        self.assertEqual(outcome(dict(secret), cfg(candidate__has_clearance=True)), "pass")
        self.assertEqual(
            outcome(job(text="Must possess or be able to obtain a clearance.")), "unsure"
        )
        citizen = job(text="Must be a U.S. citizen.")
        self.assertEqual(outcome(dict(citizen)), "pass")
        self.assertEqual(outcome(dict(citizen), cfg(candidate__us_citizen=False)), "fail")
        self.assertEqual(outcome(dict(citizen), cfg(candidate__us_citizen=None)), "unsure")

    def test_sponsorship(self):
        needs = cfg(candidate__needs_sponsorship=True)
        no = job(text="We are unable to sponsor visas for this role.")
        self.assertEqual(outcome(dict(no)), "pass")
        self.assertEqual(outcome(dict(no), needs), "fail")
        self.assertEqual(outcome(job(text="We offer visa sponsorship."), needs), "pass")
        self.assertEqual(outcome(job(sponsorship="Does Not Offer Sponsorship"), needs), "fail")
        self.assertIn("sponsorship not stated", filters.check(job(text="Python."), needs).notes)

    def test_other_checks(self):
        self.assertEqual(outcome(job(), cfg(excluded_companies=["Example Co., Inc."])), "fail")
        only = cfg(job_types=["full-time"])
        self.assertEqual(outcome(job(title="Software Engineer Intern"), only), "fail")
        pay = cfg(min_yearly_pay=90000)
        self.assertEqual(outcome(job(text="Pay: $60,000 - $70,000"), pay), "fail")
        self.assertEqual(outcome(job(text="Pay: $80K - $120K"), pay), "pass")

    def test_unsure_quotes_the_line(self):
        result = filters.check(job(text="Nice team.\nAt least two years of experience."), cfg())
        self.assertIn("At least two years", result.unsure[0])


if __name__ == "__main__":
    unittest.main()
