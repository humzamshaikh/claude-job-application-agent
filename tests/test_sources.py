import json
import unittest

from shortlist import identity, sources

from tests.helpers import NOW, Web, cfg, each, fixture

PAGES = {
    "New-Grad-Positions": fixture("simplify_listings.json"),
    "Summer2027": "[]",
    "vanshb03": "[]",
    "speedyapply": (
        "| Company | Position | Location | Salary | Posting | Age |\n"
        "|---|---|---|---|---|---|\n"
        '| <a href="https://example.com"><strong>Adatum</strong></a> | Backend Engineer | '
        'Austin, TX | $120k/yr | <a href="https://example.com/adatum/7">Apply</a> | 2d |\n'
    ),
    "search_by_date": fixture("hn_search.json"),
    "items/999": fixture("hn_thread.json"),
    "greenhouse.io": fixture("greenhouse_jobs.json"),
    "lever.co": fixture("lever_postings.json"),
    "ashbyhq.com": fixture("ashby_board.json"),
    "/External/jobs": "{}",
    "/Careers/jobs": fixture("workday_jobs.json"),
    "/Careers/job/": fixture("workday_job.json"),
}
WATCH = [
    {"company": "Contoso", "board": "greenhouse", "token": "contoso"},
    {"company": "Litware", "board": "lever", "token": "litware"},
    {"company": "Tailspin", "board": "ashby", "token": "tailspin"},
    {"company": "Fabrikam", "board": "workday", "token": "fabrikam.wd5.myworkdayjobs.com/Careers"},
]


class SourcesTest(unittest.TestCase):
    def test_every_source_gives_jobs(self):
        jobs, problems, counts = sources.gather(cfg(watch=WATCH), Web(PAGES), each, NOW)
        have = {(j["company"], j["title"]) for j in jobs}
        for want in [
            ("Northwind Payments", "Software Engineer, New Grad 2027"),
            ("Adatum", "Backend Engineer"),
            ("Litware", "Junior Full-Stack Engineer"),
            ("Contoso", "Software Engineer, New Grad"),
            ("Litware", "Software Engineer I"),
            ("Tailspin", "Software Engineer, Early Career"),
            ("Fabrikam", "Software Engineer, New Grad"),
        ]:
            self.assertIn(want, have)
        self.assertNotIn("Closed Co", {j["company"] for j in jobs})
        self.assertEqual([p for p in problems if "no jobs" not in p], [])

    def test_a_broken_source_is_named(self):
        pages = {k: v for k, v in PAGES.items() if k not in ("search_by_date", "lever.co")}
        _, problems, _ = sources.gather(cfg(watch=WATCH), Web(pages), each, NOW)
        said = "\n".join(problems)
        self.assertIn("Hacker News: the site is down", said)
        self.assertIn("Litware (watched, lever)", said)

    def test_boards_are_found_in_list_links(self):
        row = {
            "company_name": "Adatum",
            "title": "Software Engineer",
            "active": True,
            "date_posted": NOW - 86400,
            "url": "https://job-boards.greenhouse.io/adatum/jobs/1234567",
            "locations": ["Austin, TX"],
        }
        web = Web(dict(PAGES, **{"New-Grad-Positions": json.dumps([row])}))
        sources.gather(cfg(), web, each, NOW)
        self.assertTrue(any("v1/boards/adatum/" in u for u in web.asked))

    def test_a_cut_off_board_says_so(self):
        jobs = sources.read_board("F", "workday", WATCH[3]["token"], "x", Web(PAGES), None, NOW)
        self.assertEqual(jobs.total, 0)  # everything was read
        jobs = sources.read_workday("F", WATCH[3]["token"], "x", Web(PAGES), None, NOW, most=2)
        self.assertEqual(jobs.total, 3)

    def test_workday_reads_text_only_for_wanted_titles(self):
        web = Web(PAGES)
        jobs = sources.read_board(
            "Fabrikam", "workday", WATCH[3]["token"], "x", web, lambda t: "New Grad" in t, NOW
        )
        self.assertEqual(len(jobs), 3)
        self.assertIn("Python", jobs[0]["text"])
        self.assertEqual(jobs[0]["locations"][0], "California - Sacramento")
        self.assertEqual(sum("/Careers/job/" in u for u in web.asked), 1)

    def test_board_from_link(self):
        for link, want in [
            ("https://boards.greenhouse.io/acme/jobs/1", ("greenhouse", "acme")),
            ("https://boards.greenhouse.io/embed/job_app?for=acme&token=1", ("greenhouse", "acme")),
            ("https://jobs.lever.co/acme/abc", ("lever", "acme")),
            ("https://jobs.ashbyhq.com/Acme%20Co/abc", ("ashby", "Acme Co")),
            (
                "https://acme.wd1.myworkdayjobs.com/en-US/Jobs/job/x/y_R1",
                ("workday", "acme.wd1.myworkdayjobs.com/Jobs"),
            ),
            ("https://example.com/careers", None),
        ]:
            with self.subTest(link):
                self.assertEqual(sources.board_from_link(link), want)

    def test_job_posting_block(self):
        block = {
            "@graph": [
                {
                    "@type": "JobPosting",
                    "description": "<p>Python.</p><p>2+ years</p>",
                    "jobLocation": {
                        "address": {"addressLocality": "Austin", "addressRegion": "TX"}
                    },
                }
            ]
        }
        page = f'<html><script type="application/ld+json">{json.dumps(block)}</script></html>'
        found = sources.read_posting("https://example.com/job", lambda url: page)
        self.assertEqual(found["text"], "Python.\n2+ years")
        self.assertEqual(found["page_locations"], ["Austin, TX"])
        self.assertEqual(sources.read_posting("https://example.com", lambda url: "<p>hi</p>"), {})

    def test_dates(self):
        self.assertEqual(sources.stamp("2026-12-20T10:00:00-08:00"), 1797789600)
        self.assertEqual(sources.stamp("2026-12-20T18:00:00.123Z"), 1797789600)
        self.assertIsNone(sources.stamp("soon"))


class IdentityTest(unittest.TestCase):
    def test_same_job(self):
        a = {
            "company": "Acme, Inc.",
            "title": "Software Engineer, New Grad 2027",
            "url": "https://a.com/x",
        }
        b = {"company": "Acme", "title": "Software Engineer I", "url": "https://b.com/y"}
        self.assertTrue(identity.keys(a) & identity.keys(b))
        self.assertEqual(
            identity.job_id("https://acme.com/careers?gh_jid=7654321&utm_source=x"),
            identity.job_id("https://boards.greenhouse.io/acme/jobs/7654321"),
        )

    def test_different_jobs(self):
        one = "https://a.wd1.myworkdayjobs.com/S/job/Austin/Engineer_R100"
        two = "https://b.wd1.myworkdayjobs.com/S/job/Austin/Engineer_R100"
        self.assertNotEqual(identity.job_id(one), identity.job_id(two))
        c = {"company": "Acme", "title": "C++ Engineer"}
        d = {"company": "Acme", "title": "C# Engineer"}
        self.assertFalse(identity.keys(c) & identity.keys(d))


if __name__ == "__main__":
    unittest.main()
