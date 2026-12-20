"""Profile setup: guided `jobagent init`, resume pre-fill, and learned answers.

The profile is a Markdown file (config/profile.md) that the job-application skill reads to
answer form questions. It stays on the user's computer and is git-ignored.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

DECLINE = "Decline to self-identify"
LEARNED_HEADING = "## Learned answers"

# ------------------------------------------------------------------ resume pre-fill

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PHONE = re.compile(r"(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}")
_LINKEDIN = re.compile(r"(?:https?://)?(?:www\.)?linkedin\.com/in/[\w-]+/?", re.I)
_GITHUB = re.compile(r"(?:https?://)?(?:www\.)?github\.com/[\w-]+/?", re.I)
_SCHOOL = re.compile(r"\b(University|College|Institute|School of)\b[^|,\n]*", re.I)
_DEGREE = re.compile(
    r"\b(B\.?S\.?|B\.?A\.?|M\.?S\.?|Ph\.?D\.?|Bachelor(?:'s)?|Master(?:'s)?)\b[^|\n]{0,60}", re.I
)
_MONTHS = "Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec"
_GRAD = re.compile(
    rf"(?:Expected|Graduat\w*|Class of)?[:\s]*((?:{_MONTHS})[a-z]*\.?\s+20\d\d)", re.I
)


@dataclass
class ResumeFacts:
    name: str = ""
    email: str = ""
    phone: str = ""
    linkedin: str = ""
    github: str = ""
    school: str = ""
    degree: str = ""
    graduation: str = ""

    def as_defaults(self) -> dict[str, str]:
        return {k: v for k, v in self.__dict__.items() if v}


def parse_resume(text: str) -> ResumeFacts:
    """Best-effort extraction from a Markdown or plain-text resume. Always confirm with the user."""
    facts = ResumeFacts()
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if lines:
        facts.name = re.sub(r"^#+\s*|\*", "", lines[0]).strip()
    for attr, pattern in (
        ("email", _EMAIL),
        ("phone", _PHONE),
        ("linkedin", _LINKEDIN),
        ("github", _GITHUB),
    ):
        match = pattern.search(text)
        if match:
            setattr(facts, attr, match.group(0).strip().rstrip("/"))

    # Education: look in the education section if there is one, else the whole resume.
    edu = text
    section = re.search(r"^#+\s*education\b(.*?)(?=^#+\s|\Z)", text, re.I | re.M | re.S)
    if section:
        edu = section.group(1)
    school = _SCHOOL.search(edu)
    if school:
        start = edu.rfind("\n", 0, school.start()) + 1
        facts.school = re.sub(r"[*#_]", "", edu[start : school.end()]).strip(" -|")
    degree = _DEGREE.search(edu)
    if degree:
        facts.degree = re.sub(r"[*_]", "", degree.group(0)).split("|")[0].strip(" -,")
    grad = _GRAD.search(edu)
    if grad:
        facts.graduation = grad.group(1).strip()
    return facts


# ------------------------------------------------------------------ guided setup


@dataclass
class Question:
    key: str
    prompt: str
    section: str
    default: str = ""
    choices: list[str] = field(default_factory=list)


DEMOGRAPHIC_CHOICES = {
    "race": ["Asian", "Black or African American", "White", "Native American or Alaska Native",
             "Native Hawaiian or Pacific Islander", "Two or more races", DECLINE],
    "hispanic": ["Yes", "No", DECLINE],
    "veteran": ["I am a protected veteran", "I am not a protected veteran", DECLINE],
    "gender": ["Male", "Female", "Non-binary", DECLINE],
    "disability": ["Yes, I have a disability", "No, I do not have a disability", DECLINE],
}  # fmt: skip

QUESTIONS: list[Question] = [
    Question("name", "Legal name (and preferred name, if different)", "Identity and contact"),
    Question("email", "Email", "Identity and contact"),
    Question("phone", "Phone", "Identity and contact"),
    Question("linkedin", "LinkedIn URL", "Identity and contact"),
    Question("github", "GitHub or portfolio URL", "Identity and contact"),
    Question(
        "address", "Mailing address (only used when a form requires it)", "Identity and contact"
    ),
    Question("school", "School", "Education"),
    Question("degree", "Degree and major", "Education"),
    Question("graduation", "Expected graduation (e.g. June 2027)", "Education"),
    Question(
        "authorized", "Authorized to work in the US?", "Work eligibility", "Yes", ["Yes", "No"]
    ),
    Question(
        "sponsorship",
        "Will you now or in the future require sponsorship?",
        "Work eligibility",
        "No",
        ["Yes", "No"],
    ),
    Question("start_date", "Earliest start date", "Work eligibility", "Any time after graduation"),
    Question("tier1", "First-choice locations (e.g. your city, your state, Remote)", "Locations"),
    Question("tier2", "Second-choice locations", "Locations"),
    Question("relocate", "Willing to relocate?", "Locations", "Yes", ["Yes", "No"]),
    Question(
        "salary", "Salary expectation for free-text fields", "Compensation", "Flexible / negotiable"
    ),
    Question(
        "salary_number", "Salary number for numeric fields (blank to ask each time)", "Compensation"
    ),
    Question(
        "heard_about", "How did you hear about us (default answer)", "Common questions", "Job board"
    ),
    Question(
        "race", "Race/ethnicity", "Voluntary demographics", DECLINE, DEMOGRAPHIC_CHOICES["race"]
    ),
    Question(
        "hispanic",
        "Hispanic or Latino",
        "Voluntary demographics",
        DECLINE,
        DEMOGRAPHIC_CHOICES["hispanic"],
    ),
    Question(
        "veteran",
        "Veteran status",
        "Voluntary demographics",
        DECLINE,
        DEMOGRAPHIC_CHOICES["veteran"],
    ),
    Question("gender", "Gender", "Voluntary demographics", DECLINE, DEMOGRAPHIC_CHOICES["gender"]),
    Question(
        "disability",
        "Disability status",
        "Voluntary demographics",
        DECLINE,
        DEMOGRAPHIC_CHOICES["disability"],
    ),
    Question("resume_library", "Folder with your base resume(s)", "Run settings", "~/Resume"),
    Question(
        "submit_mode",
        "Submit mode (review first stops on the final page for your OK)",
        "Run settings",
        "REVIEW FIRST",
        ["REVIEW FIRST", "AUTO SUBMIT"],
    ),
]


def ask(
    question: Question,
    default: str,
    input_fn: Callable[[str], str],
    print_fn: Callable[[str], None],
) -> str:
    if question.choices:
        print_fn(f"\n{question.prompt}:")
        for i, choice in enumerate(question.choices, 1):
            marker = " (default)" if choice == default else ""
            print_fn(f"  {i}. {choice}{marker}")
        while True:
            raw = input_fn("Choose a number, or press Enter for the default: ").strip()
            if not raw:
                return default
            if raw.isdigit() and 1 <= int(raw) <= len(question.choices):
                return question.choices[int(raw) - 1]
            if raw in question.choices:
                return raw
            print_fn("  Please enter one of the numbers above.")
    hint = f" [{default}]" if default else ""
    raw = input_fn(f"{question.prompt}{hint}: ").strip()
    return raw or default


def run_interview(
    input_fn: Callable[[str], str] | None = None,
    print_fn: Callable[[str], None] | None = None,
    prefill: dict[str, str] | None = None,
) -> dict[str, str]:
    input_fn = input_fn or input  # looked up at call time so it can be patched
    print_fn = print_fn or print
    prefill = prefill or {}
    print_fn("Let's set up your profile. Press Enter to accept the value in [brackets].")
    print_fn("Demographic questions are voluntary and default to 'Decline to self-identify'.")
    return {q.key: ask(q, prefill.get(q.key, q.default), input_fn, print_fn) for q in QUESTIONS}


def render_profile(answers: dict[str, str], today: date | None = None) -> str:
    today = today or date.today()
    out = [
        "# Profile",
        "",
        f"Created by `jobagent init` on {today.isoformat()}.",
        "Edit freely; this file is git-ignored.",
        "The job-application skill answers form questions from this file and stops to ask when",
        "something required isn't covered.",
    ]
    section = ""
    for q in QUESTIONS:
        if q.section != section:
            section = q.section
            out += ["", f"## {section}"]
        out.append(f"- {q.prompt}: {answers.get(q.key, '') or '(not set)'}")
    out += [
        "",
        LEARNED_HEADING,
        "Answers saved while filling in applications.",
        "",
    ]
    return "\n".join(out)


# ------------------------------------------------------------------ learned answers

_NORM = re.compile(r"[^a-z0-9]+")


def _norm(question: str) -> str:
    return _NORM.sub(" ", question.lower()).strip()


def learn_answer(path: str | Path, question: str, answer: str) -> str:
    """Save or update a Q/A pair under '## Learned answers'. Returns 'added' or 'updated'."""
    path = Path(path)
    text = path.read_text(encoding="utf-8") if path.exists() else "# Profile\n"
    question = " ".join(question.split())
    answer = " ".join(answer.split())
    line = f"- Q: {question} | A: {answer}"
    if LEARNED_HEADING not in text:
        text = text.rstrip("\n") + f"\n\n{LEARNED_HEADING}\n"
    lines = text.splitlines()
    start = lines.index(LEARNED_HEADING)
    for i in range(start + 1, len(lines)):
        if lines[i].startswith("## "):
            break
        m = re.match(r"- Q: (.*?) \| A: ", lines[i])
        if m and _norm(m.group(1)) == _norm(question):
            lines[i] = f"- Q: {m.group(1)} | A: {answer}"  # keep the original wording
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            return "updated"
    # insert at the end of the learned section
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## ")), len(lines))
    while end > start + 1 and not lines[end - 1].strip():
        end -= 1
    lines.insert(end, line)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return "added"


def learned_answers(path: str | Path) -> dict[str, str]:
    path = Path(path)
    if not path.exists():
        return {}
    found = re.findall(r"^- Q: (.*?) \| A: (.*)$", path.read_text(encoding="utf-8"), re.M)
    return dict(found)


# ------------------------------------------------------------------ search setup (jobagent.toml)


def ask_many(
    prompt: str,
    choices: list[tuple[str, str]],
    default: list[str],
    input_fn: Callable[[str], str],
    print_fn: Callable[[str], None],
) -> list[str]:
    """Pick several options by number, e.g. '1,3'. ``choices`` is (value, label) pairs."""
    print_fn(f"\n{prompt}:")
    for i, (value, label) in enumerate(choices, 1):
        marker = " (default)" if value in default else ""
        print_fn(f"  {i}. {label}{marker}")
    while True:
        raw = input_fn("Choose numbers separated by commas, or press Enter for the default: ")
        if not raw.strip():
            return default
        picks = [p.strip() for p in raw.split(",") if p.strip()]
        if picks and all(p.isdigit() and 1 <= int(p) <= len(choices) for p in picks):
            return list(dict.fromkeys(choices[int(p) - 1][0] for p in picks))
        print_fn("  Please enter numbers from the list, like 1,3.")


def run_search_interview(
    input_fn: Callable[[str], str] | None = None,
    print_fn: Callable[[str], None] | None = None,
    prefill: dict[str, str] | None = None,
) -> dict[str, object]:
    """Questions for the [candidate] block of jobagent.toml."""
    from jobagent.config import WORK_AUTHORIZATION
    from jobagent.presets import CANDIDATE_PRESETS, ROLE_FAMILIES

    input_fn = input_fn or input
    print_fn = print_fn or print
    prefill = prefill or {}
    print_fn("\nNow, what you're looking for.")
    types = list(CANDIDATE_PRESETS)
    type_q = Question("type", "What are you looking for", "Search", "new-grad", types)
    print_fn("  " + "; ".join(f"{p.name} = {p.label}" for p in CANDIDATE_PRESETS.values()))
    kind = ask(type_q, "new-grad", input_fn, print_fn)
    preset = CANDIDATE_PRESETS[kind]
    families = ask_many(
        "Which kinds of roles",
        [(f.name, f.label) for f in ROLE_FAMILIES.values()],
        ["software"],
        input_fn,
        print_fn,
    )
    degree_q = Question("degree", "Degree", "Search", preset.default_degree,
                        ["Associate's", "Bachelor's", "Master's", "PhD", "MBA"])  # fmt: skip
    degree = ask(degree_q, preset.default_degree, input_fn, print_fn)
    grad_default = _graduation_to_yyyymm(prefill.get("graduation", ""))
    graduation = ask(
        Question("graduation", "Graduation month, expected or actual (YYYY-MM)", "Search"),
        grad_default,
        input_fn,
        print_fn,
    )
    terms: list[str] = []
    if preset.is_internship:
        raw_terms = ask(
            Question("terms", "Internship terms, comma-separated (e.g. Summer 2027)", "Search"),
            "",
            input_fn,
            print_fn,
        )
        terms = [t.strip() for t in raw_terms.split(",") if t.strip()]
    auth = ask(
        Question("work_authorization", "Work authorization", "Search", "us-citizen",
                 list(WORK_AUTHORIZATION)),
        prefill.get("work_authorization", "us-citizen"),
        input_fn,
        print_fn,
    )  # fmt: skip
    sponsor_default = "Yes" if auth.startswith("f1") or auth == "h1b" else "No"
    sponsor = ask(
        Question("needs_sponsorship", "Will you need visa sponsorship now or later?", "Search",
                 sponsor_default, ["Yes", "No"]),
        prefill.get("sponsorship", sponsor_default),
        input_fn,
        print_fn,
    )  # fmt: skip
    return {
        "type": kind,
        "role_families": families,
        "degree": degree,
        "graduation": graduation,
        "terms": terms,
        "needs_sponsorship": sponsor == "Yes",
        "work_authorization": auth,
    }


_MONTH_ABBR = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
_MONTH_NUM = {m: i for i, m in enumerate(_MONTH_ABBR, 1)}


def _graduation_to_yyyymm(text: str) -> str:
    m = re.search(r"([A-Za-z]{3})[a-z]*\.?\s+(20\d\d)", text or "")
    if m and m.group(1).lower() in _MONTH_NUM:
        return f"{m.group(2)}-{_MONTH_NUM[m.group(1).lower()]:02d}"
    return ""


def _toml_value(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(v) for v in value) + "]"
    return '"' + str(value).replace("\\", "\\\\").replace('"', '\\"') + '"'


def render_candidate_block(answers: dict[str, object]) -> str:
    lines = ["[candidate]"]
    for key in ("type", "role_families", "degree", "graduation", "terms", "needs_sponsorship",
                "work_authorization"):  # fmt: skip
        lines.append(f"{key} = {_toml_value(answers[key])}")
    return "\n".join(lines) + "\n"


def write_search_config(answers: dict[str, object], template: Path, out: Path) -> None:
    """Write jobagent.toml: the template with its [candidate] block replaced."""
    block = render_candidate_block(answers)
    if template.exists():
        text = template.read_text(encoding="utf-8")
        pattern = re.compile(r"^\[candidate\]\n(?:(?!^\[).*\n)*", re.M)
        if pattern.search(text):
            # keep any comment lines that sat between [candidate] and the next table
            text = pattern.sub(block + "\n", text, count=1)
        else:
            text = block + "\n" + text
    else:
        text = block
    out.write_text(text, encoding="utf-8")
