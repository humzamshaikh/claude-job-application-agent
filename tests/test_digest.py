import csv
import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path

from shortlist import UserError, config, digest, state

from tests.helpers import NOW, Web, each, settings

TODAY = dt.date(2026, 12, 21)


def row(company, title="Software Engineer", where="Austin, TX", **extra):
    made = {
        "company_name": company,
        "title": title,
        "active": True,
        "date_posted": NOW - 3600,
        "url": f"https://example.com/{company.lower().replace(' ', '-')}/{len(title)}",
        "locations": [where],
    }
    return dict(made, **extra)


class DigestTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.rows = [row("Adatum"), row("Contoso"), row("Fabrikam", "Senior Software Engineer")]
        self.change()

    def change(self, **changes):
        quiet = {"lists": True, "boards_from_lists": False, "hacker_news": False}
        self.cfg = config.parse(json.dumps(settings(sources=quiet, **changes)))

    def gather(self, extra=(), today=TODAY):
        web = Web(
            {
                "New-Grad-Positions": json.dumps(self.rows),
                "listings.json": "[]",
                "NEW_GRAD_USA": "",
                "example.com/contoso": '<script type="application/ld+json">'
                '{"@type": "JobPosting", "description": "We use Python and React."}</script>',
            }
        )
        return digest.build(self.home, self.cfg, NOW, today, None, extra, web, each)

    def save(self, jobs, dropped=(), today=TODAY):
        ranked = {"jobs": [{"id": j["id"], "why": "fits"} for j in jobs]}
        ranked["dropped"] = [{"id": j["id"], "reason": "asks for more"} for j in dropped]
        return digest.save(self.home, self.cfg, ranked, today)

    def companies(self, **kw):
        return [j["company"] for j in self.gather(**kw)[1]]

    def test_ranks_reads_text_and_counts_unread(self):
        summary, jobs = self.gather()
        self.assertEqual([j["company"] for j in jobs], ["Contoso", "Adatum"])
        self.assertEqual(jobs[0]["have"], ["python", "react"])
        self.assertEqual(summary["not_read"], 1)
        self.assertEqual(summary["filtered"], {"seniority": 1})
        self.assertIn("speedyapply new grad list", "\n".join(summary["problems"]))

    def test_shown_jobs_do_not_come_back(self):
        _, jobs = self.gather()
        self.assertEqual(len(self.companies()), 2)  # nothing is remembered until it is saved
        self.save(jobs)
        self.assertEqual(self.companies(), [])

    def test_loosening_a_filter_brings_jobs_back(self):
        _, (contoso, adatum) = self.gather()
        self.save([contoso], [adatum])
        self.assertEqual(self.companies(), [])
        self.change(candidate__max_years_experience=6)
        self.assertEqual(sorted(self.companies()), ["Adatum", "Fabrikam"])

    def test_unranked_jobs_are_listed_and_come_back(self):
        _, jobs = self.gather()
        text = self.save(jobs[:1])
        self.assertIn("- Adatum: [Software Engineer](https://example.com/adatum/17)", text)
        self.assertEqual(self.companies(), ["Adatum"])

    def test_numbers_limits_and_pick(self):
        self.change(limits={"full-time": 1})
        self.rows.append(row("Litware", "Software Engineer Intern"))
        _, jobs = self.gather()
        text = self.save(jobs)
        self.assertIn("**2. Litware**", text)
        self.assertIn("## Over the limit\n\n3. Adatum", text)
        date, picked = state.pick(self.home, [3, 1])
        self.assertEqual(
            (date, [j["company"] for j in picked]), ("2026-12-21", ["Adatum", "Contoso"])
        )
        with self.assertRaisesRegex(UserError, "no number 9"):
            state.pick(self.home, [9])

    def test_second_digest_on_a_day_keeps_counting(self):
        self.save(self.gather()[1])
        self.rows.append(row("Litware"))
        self.assertIn("**3. Litware**", self.save(self.gather()[1]))
        self.assertEqual(state.pick(self.home, [1, 3])[1][1]["company"], "Litware")

    def test_save_rejects_bad_input(self):
        _, jobs = self.gather()
        with self.assertRaisesRegex(UserError, "not in the gathered list"):
            digest.save(self.home, self.cfg, {"jobs": [{"id": "nope"}]}, TODAY)
        with self.assertRaisesRegex(UserError, "more than once"):
            self.save(jobs, jobs[:1])
        self.save(jobs)
        with self.assertRaisesRegex(UserError, "already saved"):
            self.save(jobs)

    def test_extra_jobs_get_the_same_filters(self):
        extra = [
            {"company": "Wingtip", "title": "Backend Engineer", "locations": "Remote"},
            {"company": "Proseware", "title": "Director, Software Engineering"},
        ]
        got = self.companies(extra=extra)
        self.assertIn("Wingtip", got)
        self.assertNotIn("Proseware", got)

    def test_applied_jobs_are_left_out(self):
        entry = {"company": "Adatum", "role": "Software Engineer", "link": "https://x.com/1"}
        state.log(self.home, entry)
        summary, jobs = self.gather()
        self.assertEqual([j["company"] for j in jobs], ["Contoso"])
        self.assertEqual(summary["already_applied"], ["Adatum"])

    def test_why_covers_kept_filtered_and_unseen(self):
        with self.assertRaisesRegex(UserError, "Nothing has been gathered"):
            digest.why(self.home, "Adatum")
        self.rows.append(row("Litware", date_posted=NOW - 40 * 86400))
        self.gather()
        for company, said in (
            ("adatum", "KEPT: Adatum"),
            ("Fabrikam", "FILTERED OUT: Fabrikam | Senior Software Engineer | seniority"),
            ("Litware", "none that are new"),
            ("Stripe", "No source that was read"),
        ):
            with self.subTest(company=company):
                self.assertIn(said, digest.why(self.home, company))

    def test_why_names_an_unread_board(self):
        self.change(watch=[{"company": "Wingtip", "board": "lever", "token": "wingtip"}])
        self.gather()
        self.assertIn("couldn't be read", digest.why(self.home, "Wingtip"))

    def test_unread_note_is_not_repeated(self):
        _, jobs = self.gather()
        adatum = next(j for j in jobs if j["company"] == "Adatum")
        ranked = {"jobs": [{"id": adatum["id"], "catch": "Requirements could not be read"}]}
        text = digest.save(self.home, self.cfg, ranked, TODAY)
        self.assertNotIn("; requirements not read", text)

    def test_company_screen(self):
        self.assertEqual(self.gather()[0]["to_screen"], [])  # off until something is written
        (self.home / "screen.md").write_text("# Avoid\n<!-- help -->\nSkip agencies.\n")
        self.assertEqual(self.gather()[0]["to_screen"], ["Adatum", "Contoso"])
        screen = config.fingerprint(config.screen_text(self.home))
        state.save_verdict(self.home, screen, "Adatum", "exclude", "agency", TODAY)
        summary, jobs = self.gather()
        self.assertEqual(([j["company"] for j in jobs], summary["to_screen"]), (["Contoso"],) * 2)
        (self.home / "screen.md").write_text("Skip banks.\n")
        self.assertEqual(self.gather()[0]["to_screen"], ["Adatum", "Contoso"])

    def test_no_source_at_all_is_an_error(self):
        with self.assertRaisesRegex(UserError, "No source could be read"):
            digest.build(self.home, self.cfg, NOW, TODAY, fetch=Web({}), each=each)


class TrackerTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)

    def test_log_status_and_duplicates(self):
        entry = {"company": "Acme", "role": "=Engineer", "link": "https://x.com/1"}
        state.log(self.home, entry)
        with self.assertRaisesRegex(UserError, "already in the tracker"):
            state.log(self.home, entry)
        state.set_status(self.home, "acme inc", "Interviewing", next_step="Call")
        with (self.home / "tracker.csv").open(newline="") as f:
            (saved,) = csv.DictReader(f)
        self.assertEqual(saved["status"], "Interviewing")
        self.assertEqual(saved["role"], "'=Engineer")  # can't run as a spreadsheet formula

    def test_extra_columns_survive(self):
        (self.home / "tracker.csv").write_text("company,role,link,mine\nAcme,Dev,,keep\n")
        state.log(self.home, {"company": "Other", "role": "Dev", "link": ""})
        self.assertEqual(state.read_tracker(self.home)[0]["mine"], "keep")


if __name__ == "__main__":
    unittest.main()
