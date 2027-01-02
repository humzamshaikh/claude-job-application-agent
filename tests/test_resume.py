import importlib.util
import tempfile
import unittest
from pathlib import Path

from shortlist import UserError, resume

from tests.helpers import FIXTURES

FACTS = (FIXTURES / "facts.md").read_text(encoding="utf-8")
GOOD = (FIXTURES / "resume.md").read_text(encoding="utf-8")


class CheckTest(unittest.TestCase):
    def problems(self, old="", new=""):
        self.assertIn(old, GOOD)
        return "\n".join(resume.check(GOOD.replace(old, new, 1) if old else GOOD, FACTS)[0])

    def test_honest_resume_passes_and_shows_rewording(self):
        problems, changes = resume.check(GOOD, FACTS)
        self.assertEqual(problems, [])
        self.assertEqual(len(changes), 1)
        self.assertIn("Cut nightly report time", changes[0][1])

    def test_inventions_are_rejected(self):
        for old, new, why in [
            ("by 40%", "by 60%", "60%"),
            ("for 12 staff", "for 12+ staff", "12+"),
            ("for 12 staff", "for twelve staff in three offices", "3"),
            ("with Python", "with Python and Kubernetes", "kubernetes"),
            ("in React", "in React for Globex", "Globex"),
            ("Built an inventory", "Led a team that built an inventory", "doesn't say this: led"),
            ("Python, SQL", "Python, Rust, SQL", '"Rust"'),
            ("| Woodgrove Labs |", "| Globex |", "no single heading"),
            ("Software Engineering Intern |", "Senior Software Engineer |", "no single heading"),
            ("Jun 2026 - Aug 2026", "Jan 2026 - Aug 2026", "no single heading"),
            ("fact: lab-1", "fact: lab-9", "no fact called lab-9"),
            (" <!-- fact: lab-1 -->", "", "no note saying"),
            ("fact: lab-1", "fact: pantry-1", "belongs under"),
            ("jordan@example.com", "other@example.com", "Contact section"),
            ("# Jordan Rivera", "# Jordan Rivers", "this name"),
            ("https://example.com/jordan", "https://example.com/other", "the link"),
        ]:
            with self.subTest(new):
                self.assertIn(why, self.problems(old, new))

    def test_same_number_written_as_a_word_passes(self):
        self.assertEqual(self.problems("for 12 staff", "for twelve staff"), "")

    def test_bad_facts_file(self):
        with self.assertRaisesRegex(UserError, "no id in front"):
            resume.Facts("## Contact\n- Name: A\n## Projects\n### X\n- Built a thing\n")
        with self.assertRaisesRegex(UserError, "used twice"):
            resume.Facts("## Contact\n- Name: A\n## Projects\n### X\n- [a] One\n- [a] Two\n")


@unittest.skipUnless(
    importlib.util.find_spec("reportlab") and importlib.util.find_spec("docx"),
    "needs reportlab and python-docx",
)
class RenderTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.out = Path(folder.name)

    def test_one_page_pdf_and_word(self):
        self.assertEqual(resume.to_pdf(GOOD, self.out / "a.pdf", "Jordan Rivera"), 1)
        self.assertTrue((self.out / "a.pdf").read_bytes().startswith(b"%PDF"))
        resume.to_word(GOOD, self.out / "a.docx", "Jordan Rivera")
        import docx

        text = "\n".join(p.text for p in docx.Document(str(self.out / "a.docx")).paragraphs)
        self.assertIn("Woodgrove Labs", text)
        self.assertNotIn("fact:", text)

    def test_too_long(self):
        long = GOOD + "- Another line about the same work. <!-- fact: lab-1 -->\n" * 90
        self.assertGreater(resume.to_pdf(long, self.out / "b.pdf", "Jordan Rivera"), 1)

    def test_unprintable_character_is_named(self):
        with self.assertRaisesRegex(UserError, "→"):
            resume.to_pdf(GOOD + "- A → B\n", self.out / "c.pdf", "Jordan Rivera")


if __name__ == "__main__":
    unittest.main()
