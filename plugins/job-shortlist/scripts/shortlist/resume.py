"""Checking a tailored resume against facts.md, and turning it into PDF and Word.

This catches invented details: numbers, skills, employers, titles, dates. It can't judge whether
honest words have been stretched, so the reworded lines are always printed for the person to read.
"""

import html
import re

from . import UserError

FACT = re.compile(r"<!--\s*facts?:\s*([^>]*?)\s*-->")
LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
_COUNTED = "two three four five six seven eight nine ten eleven twelve"
COUNTS = {word: n for n, word in enumerate(_COUNTED.split(), 2)}
NUMBER = re.compile(
    r"(?<![A-Za-z\d.])([$€£]?)(\d[\d,]*(?:\.\d+)?)\s?(%|percent\b|\+|x\b|k\b|m\b|ms\b|million\b)?",
    re.I,
)
SECTIONS = {
    "summary", "education", "experience", "work experience", "professional experience", "projects",
    "skills", "technical skills", "leadership", "activities", "leadership and activities", "awards",
    "honors and awards", "certifications", "publications", "volunteering", "volunteer experience",
    "coursework", "relevant coursework", "research", "research experience",
}  # fmt: skip
# Checked in any capitalization.
TECH = """
python java javascript typescript kotlin scala ruby rust golang php perl matlab haskell elixir
dart c++ c# .net f# sql nosql html css sass react angular vue svelte next.js nuxt node.js
express.js django fastapi flask rails laravel spring boot graphql grpc websocket redux tailwind
bootstrap webpack vite jquery flutter react native swiftui android ios aws azure gcp google cloud
lambda dynamodb s3 ec2 ecs eks rds cloudformation cdk api gateway firebase supabase vercel heroku
docker kubernetes terraform ansible helm jenkins github actions gitlab ci circleci argocd
prometheus grafana datadog splunk linux bash powershell postgresql postgres mysql sqlite mongodb
redis cassandra elasticsearch snowflake bigquery redshift databricks spark hadoop kafka rabbitmq
airflow dbt tableau power bi looker excel pandas numpy scipy scikit-learn tensorflow pytorch keras
hugging face langchain openai anthropic llm rag opencv cuda jupyter git github jira confluence
figma postman selenium cypress playwright jest pytest junit mockito cucumber verilog vhdl fpga
arduino raspberry pi ros unity unreal opengl webgl solidity blockchain agile scrum tdd ci/cd
microservices serverless machine learning deep learning computer vision natural language
processing nlp embedded rtos
"""
PHRASES = [
    "spring boot", "react native", "google cloud", "api gateway", "github actions", "gitlab ci",
    "power bi", "hugging face", "raspberry pi", "machine learning", "deep learning",
    "computer vision", "natural language processing",
]  # fmt: skip
# Everyday words too, so only the capitalized form counts.
CASED = ["Go", "R", "C", "Swift", "Spring", "Express", "Flask", "Rails", "REST", "Unity", "Boot"]

# Claims of responsibility, which are easy to add without noticing.
CLAIMS = re.compile(
    r"\b(led|lead|leading|managed|managing|supervised|directed|headed|founded|founder|owned|"
    r"architected|mentored|award\w*|expert|senior|principal)\b",
    re.I,
)


def _terms():
    text = " ".join(TECH.split())
    for p in PHRASES:
        text = re.sub(rf"(?<!\S){re.escape(p)}(?!\S)", " ", text)
    return sorted(set(text.split()) - {"boot", "spring", "flask", "rails", "unity"}) + PHRASES


TERMS = _terms()


def strip_marks(text):
    text = FACT.sub("", text)
    text = LINK.sub(r"\1 \2", text)
    return re.sub(r"\*+|`", "", text).strip()


def norm(text):
    text = re.sub(r"[–—]", "-", strip_marks(text)).lower()
    return " ".join(re.sub(r"[^\w+#.%$/@&-]", " ", text).split()).strip(". ")


def numbers(text):
    out = set()
    text = strip_marks(text)
    for sign, digits, unit in NUMBER.findall(text):
        unit = {"percent": "%", "million": "m"}.get(unit.lower(), unit.lower())
        value = float(digits.replace(",", ""))
        if unit == "k":
            value, unit = value * 1000, ""
        out.add((sign, value, unit))
    for word in re.findall(r"[a-z]+", text.lower()):
        if word in COUNTS:
            out.add(("", float(COUNTS[word]), ""))
    return out


def _shown(number):
    sign, value, unit = number
    return f"{sign}{value:g}{unit}"


def _mentions(term, text, cased=False):
    flags = 0 if cased else re.I
    return re.search(rf"(?<![\w+#.]){re.escape(term)}(?![\w+#]|\.\w)", text, flags)


def tech(text):
    text = strip_marks(text)
    return {t for t in TERMS if _mentions(t, text)} | {t for t in CASED if _mentions(t, text, True)}


def _stem(word):
    word = re.sub(r"['’]s$", "", word.lower())
    return word[:-1] if len(word) > 3 and word.endswith("s") else word


def names(text):
    """Capitalized words that aren't just starting a sentence."""
    out = []
    for piece in re.split(r"(?<=[.:;!?])\s+", strip_marks(text)):
        for word in re.findall(r"[A-Za-z][\w'’+#-]*", piece)[1:]:
            if word[0].isupper():
                out.append(word)
    return out


class Facts:
    def __init__(self, text):
        self.text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
        self.bullets, self.entry_of, self.entries = {}, {}, {}
        self.contact, self.skills = [], []
        section, entry = "", None
        problems = []
        for raw in self.text.splitlines():
            line = raw.strip()
            if line.startswith("## "):
                section, entry = line[3:].strip().lower(), None
            elif line.startswith("### "):
                entry = line[4:].strip()
                self.entries[entry] = [norm(p) for p in entry.split("|")]
            elif line.startswith("- "):
                body = line[2:].strip()
                if section == "contact":
                    self.contact.append(body.split(":", 1)[-1].strip())
                    continue
                if section == "skills":
                    listed = body.split(":", 1)[-1]
                    self.skills += [norm(s) for s in listed.split(",") if s.strip()]
                    continue
                m = re.match(r"\[([\w-]+)\]\s+(.+)", body)
                if not m:
                    problems.append(
                        f'this fact has no id in front, such as [acme-1]: "{body[:70]}"'
                    )
                elif m[1] in self.bullets:
                    problems.append(f"the id [{m[1]}] is used twice")
                else:
                    self.bullets[m[1]], self.entry_of[m[1]] = m[2], entry
        if not self.contact:
            problems.append('there is no "## Contact" section')
        if not self.bullets:
            problems.append("there are no facts yet")
        if problems:
            raise UserError("facts.md needs fixing:\n" + "\n".join(f"- {p}" for p in problems))
        words = re.findall(r"[A-Za-z][\w'’+#-]*", strip_marks(self.text))
        self.words = {_stem(w) for w in words}


def check(resume, facts_text):
    """(problems, changes). Changes pair each reworded line with the fact it came from."""
    facts = Facts(facts_text)
    problems, changes = [], []
    contact = {norm(c) for c in facts.contact} | {
        norm(part) for c in facts.contact for m in LINK.finditer(c) for part in m.groups()
    }
    links = {u.lower().rstrip("/") for u in re.findall(r"https?://[^\s)]+", facts.text)}
    section, entry_heading, has_name = None, None, False

    def bad(n, line, why):
        problems.append(f'line {n}: {why}\n    "{strip_marks(line)[:110]}"')

    for n, raw in enumerate(resume.splitlines(), 1):
        line = raw.strip()
        if not strip_marks(line) or line == "---":
            continue
        for url in re.findall(r"\]\((https?://[^\s)]+)", line):
            if url.lower().rstrip("/") not in links:
                bad(n, line, f"the link {url} is not in facts.md")
        if line.startswith("# "):
            has_name = True
            if norm(line[2:]) not in contact:
                bad(n, line, "this name is not in the Contact section of facts.md")
        elif line.startswith("## "):
            section, entry_heading = line[3:].strip().lower(), None
            if section not in SECTIONS and norm(section) not in norm(facts.text):
                bad(n, line, "this section name is neither a usual one nor in facts.md")
        elif section is None:
            for part in re.split(r"\s*[|•·]\s*", line):
                text = norm(LINK.sub(r"\1", FACT.sub("", part)))
                if text and text not in contact:
                    bad(n, line, f'"{strip_marks(part)}" is not in the Contact section of facts.md')
        elif line.startswith("### "):
            parts = [norm(p) for p in line[4:].split("|")]
            entry_heading = next(
                (e for e, known in facts.entries.items() if all(p in known for p in parts)), None
            )
            if not entry_heading:
                bad(n, line, "no single heading in facts.md has this title, place and dates")
                entry_heading = "?"
        elif "skills" in section:
            listed = re.sub(r"^-\s+", "", FACT.sub("", line)).replace("**", "")
            for skill in listed.split(":", 1)[-1].split(","):
                if norm(skill) and norm(skill) not in facts.skills:
                    bad(n, line, f'"{skill.strip()}" is not in the Skills section of facts.md')
        else:
            _check_line(n, line, entry_heading, facts, bad, changes)
    if not has_name:
        problems.insert(0, 'the resume has no "# Name" line')
    return problems, changes


def _check_line(n, line, heading, facts, bad, changes):
    marks = FACT.findall(line)
    ids = [i for m in marks for i in re.split(r"[,\s]+", m) if i]
    if not ids:
        return bad(
            n, line, "no note saying which fact this comes from, such as <!-- fact: acme-1 -->"
        )
    unknown = [i for i in ids if i not in facts.bullets]
    if unknown:
        return bad(n, line, f"facts.md has no fact called {', '.join(unknown)}")
    for i in ids:
        home = facts.entry_of[i]
        if heading and heading != "?" and home != heading:
            bad(n, line, f'fact {i} belongs under "{home}", not here')
    source = " ".join(facts.bullets[i] for i in ids)
    extra = numbers(line) - numbers(source)
    if extra:
        bad(n, line, f"these numbers are not in the fact: {', '.join(sorted(map(_shown, extra)))}")
    new = tech(line) - tech(source)
    if new:
        bad(n, line, f"these skills are not in the fact: {', '.join(sorted(new))}")
    claims = {c.lower() for c in CLAIMS.findall(strip_marks(line))} - {
        c.lower() for c in CLAIMS.findall(source)
    }
    if claims:
        bad(n, line, f"the fact doesn't say this: {', '.join(sorted(claims))}")
    lower = {t.lower() for t in new}
    strange = {w for w in names(line) if _stem(w) not in facts.words and w.lower() not in lower}
    if strange:
        bad(n, line, f"these names are not anywhere in facts.md: {', '.join(sorted(strange))}")
    if norm(line.lstrip("- ")) != norm(source):
        changes.append((strip_marks(source), strip_marks(re.sub(r"^-\s+", "", line))))


# ---------- PDF and Word ----------
def blocks(text):
    """(kind, text) for each line, with the fact notes removed."""
    out, section = [], None
    for raw in re.sub(r"<!--.*?-->", "", text, flags=re.S).splitlines():
        line = raw.strip()
        if not line or line == "---":
            continue
        for mark, kind in (("### ", "entry"), ("## ", "section"), ("# ", "name"), ("- ", "bullet")):
            if line.startswith(mark):
                out.append((kind, line[len(mark) :].strip()))
                section = section or (kind == "section")
                break
        else:
            out.append(("text" if section else "contact", line))
    return out


def _runs(text):
    """Split inline Markdown into (text, style, link) pieces."""
    pattern = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)|\*\*(.+?)\*\*|\*([^*]+)\*")
    at = 0
    for m in pattern.finditer(text):
        if m.start() > at:
            yield text[at : m.start()], "", None
        if m[1]:
            yield m[1], "", m[2]
        else:
            yield (m[3], "b", None) if m[3] else (m[4], "i", None)
        at = m.end()
    if text[at:]:
        yield text[at:], "", None


def _markup(text):
    out = []
    for piece, style, link in _runs(text):
        piece = html.escape(piece, quote=False)
        if link:
            piece = f'<link href="{html.escape(link)}">{piece}</link>'
        out.append(f"<{style}>{piece}</{style}>" if style else piece)
    return "".join(out)


def to_pdf(text, path, person):
    """Write the PDF, shrinking the type a little if needed. Returns the number of pages."""
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate

    odd = sorted({c for c in text if c not in "\n\t" and not _prints(c)})
    if odd:
        raise UserError(f"The PDF font can't print: {' '.join(odd)}. Replace these characters.")
    pages = 0
    for size in (10.5, 10, 9.6, 9.3, 9):
        base = ParagraphStyle("base", fontName="Times-Roman", fontSize=size, leading=size * 1.19)
        center = ParagraphStyle("center", parent=base, alignment=1)
        styles = {
            "text": base,
            "contact": center,
            "name": ParagraphStyle(
                "name", parent=center, fontName="Times-Bold", fontSize=17, leading=21
            ),
            "section": ParagraphStyle(
                "section", parent=base, fontName="Times-Bold", fontSize=size + 1.3, spaceBefore=5
            ),
            "entry": ParagraphStyle("entry", parent=base, fontName="Times-Bold", spaceBefore=3),
            "bullet": ParagraphStyle("bullet", parent=base, leftIndent=12, bulletIndent=3),
        }
        flow = []
        for kind, line in blocks(text):
            flow.append(
                Paragraph(_markup(line), styles[kind], bulletText="•" if kind == "bullet" else None)
            )
            if kind == "section":
                flow.append(
                    HRFlowable(
                        width="100%", thickness=0.4, color="#999999", spaceBefore=1, spaceAfter=2
                    )
                )
        doc = SimpleDocTemplate(
            str(path),
            pagesize=letter,
            leftMargin=45,
            rightMargin=45,
            topMargin=36,
            bottomMargin=32,
            title=f"{person} Resume",
            author=person,
        )
        doc.build(flow)
        pages = doc.page
        if pages == 1:
            break
    return pages


def _prints(char):
    try:
        char.encode("cp1252")
        return True
    except UnicodeEncodeError:
        return False


def to_word(text, path, person):
    import docx
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Inches, Pt

    doc = docx.Document()
    doc.core_properties.author = person
    doc.core_properties.title = f"{person} Resume"
    page = doc.sections[0]
    page.page_width, page.page_height = Inches(8.5), Inches(11)
    page.left_margin = page.right_margin = Inches(0.65)
    page.top_margin = page.bottom_margin = Inches(0.5)
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size = "Times New Roman", Pt(10)
    normal.paragraph_format.space_after = Pt(0)
    looks = {"name": (17, True), "section": (11.5, True), "entry": (10, True)}
    styles = {
        "bullet": "List Bullet",
        "section": "Heading 1",
        "entry": "Heading 2",
    }
    for kind, line in blocks(text):
        para = doc.add_paragraph(style=styles.get(kind))
        para.paragraph_format.space_after = Pt(0)
        para.paragraph_format.space_before = Pt({"section": 6, "entry": 3}.get(kind, 0))
        if kind in ("name", "contact"):
            para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        size, bold = looks.get(kind, (10, False))
        for piece, style, link in _runs(line):
            run = para.add_run(piece)
            run.font.size, run.font.name = Pt(size), "Times New Roman"
            run.font.color.rgb = docx.shared.RGBColor(0, 0, 0)
            run.bold, run.italic = bold or style == "b", style == "i"
            fonts = run._element.get_or_add_rPr().get_or_add_rFonts()
            fonts.set(qn("w:eastAsia"), "Times New Roman")
            if link:
                target = doc.part.relate_to(
                    link,
                    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
                    is_external=True,
                )
                wrap = OxmlElement("w:hyperlink")
                wrap.set(qn("r:id"), target)
                para._p.append(wrap)
                wrap.append(run._element)
    doc.save(str(path))
