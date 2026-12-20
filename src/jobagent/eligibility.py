"""Eligibility checks that matter to students: visa/sponsorship, degree level, internship terms
versus graduation date, "must return to school" clauses, and application deadlines.
"""

from __future__ import annotations

import re
from datetime import date

from jobagent.config import CandidateConfig
from jobagent.models import Job

# ------------------------------------------------------------------ sponsorship / visa

NO_SPONSORSHIP = re.compile(
    r"(unable|not able|cannot|can't|won't|will not|do not|does not|don't|no)\s+"
    r"(?:\w+\s+){0,3}?(sponsor|sponsorship)|"
    r"sponsorship (?:is )?not (?:available|offered|provided)|"
    r"without (?:the need for )?(?:current or future )?(?:visa )?sponsorship",
    re.I,
)
CITIZENSHIP = re.compile(
    r"u\.?s\.? citizen(?:ship)?(?: is)? required|must be a u\.?s\.? citizen|"
    r"requires? u\.?s\.? citizenship|u\.?s\.? citizens only|itar|export control",
    re.I,
)
CLEARANCE = re.compile(r"\b(ts/sci|top secret|security clearance|polygraph)\b", re.I)
OFFERS_SPONSORSHIP = re.compile(
    r"(will|can|able to|happy to|we) (?:\w+\s+){0,2}?sponsor|visa sponsorship (?:is )?available|"
    r"h-?1b sponsorship", re.I
)  # fmt: skip
OPT_CPT = re.compile(r"\b(stem[- ]opt|opt|cpt)\b", re.I)


def visa_flags(job: Job) -> list[str]:
    text = f"{job.title}\n{job.description}\n{job.sponsorship}"
    flags = []
    if job.sponsorship == "Does Not Offer Sponsorship" or NO_SPONSORSHIP.search(text):
        flags.append("no sponsorship")
    if job.sponsorship == "U.S. Citizenship is Required" or CITIZENSHIP.search(text):
        flags.append("US citizenship required")
    if CLEARANCE.search(text):
        flags.append("security clearance")
    offers = job.sponsorship == "Offers Sponsorship" or OFFERS_SPONSORSHIP.search(text)
    if offers and "no sponsorship" not in flags:
        flags.append("offers sponsorship")
    if OPT_CPT.search(job.description):
        flags.append("mentions OPT/CPT")
    return flags


def visa_blocker(flags: list[str], candidate: CandidateConfig) -> str:
    """A reason this candidate can't apply, or ''."""
    if candidate.needs_sponsorship and "no sponsorship" in flags:
        return "visa: no sponsorship"
    citizen = candidate.work_authorization == "us-citizen"
    if not citizen and "US citizenship required" in flags:
        return "visa: US citizenship required"
    if not citizen and "security clearance" in flags:
        return "visa: clearance (usually citizens only)"
    return ""


# ------------------------------------------------------------------ terms and graduation

_TERM = re.compile(r"(winter|spring|summer|fall|autumn)\s+(20\d\d)", re.I)
_TERM_START_MONTH = {"winter": 1, "spring": 3, "summer": 6, "fall": 9, "autumn": 9}
_TERM_END_MONTH = {"winter": 3, "spring": 5, "summer": 8, "fall": 12, "autumn": 12}


def parse_graduation(value: str) -> date | None:
    m = re.match(r"(20\d\d)-(\d{1,2})", value or "")
    return date(int(m.group(1)), int(m.group(2)), 1) if m else None


def term_bounds(term: str) -> tuple[date, date] | None:
    m = _TERM.search(term)
    if not m:
        return None
    season, year = m.group(1).lower(), int(m.group(2))
    return date(year, _TERM_START_MONTH[season], 1), date(year, _TERM_END_MONTH[season], 28)


def term_matches(job: Job, wanted: list[str]) -> bool:
    """No terms on either side means no constraint."""
    if not wanted or not job.terms:
        return True
    want = {t.lower() for t in wanted}
    return any(t.lower() in want for t in job.terms)


def starts_after_graduation(job: Job, graduation: date | None) -> bool:
    """Every listed term starts after you graduate (internships usually need student status)."""
    if graduation is None or not job.terms:
        return False
    bounds = [b for b in (term_bounds(t) for t in job.terms) if b]
    return bool(bounds) and all(start > graduation for start, _ in bounds)


RETURN_TO_SCHOOL = re.compile(
    r"return(?:ing)? to (?:school|your studies|university|college|campus)|"
    r"continuing (?:student|education|enrollment)|"
    r"(?:enrolled|enrollment)[^.]{0,80}"
    r"(?:after|following|upon completion of) (?:the|this) internship|"
    r"at least one (?:semester|quarter|term) (?:of school )?(?:remaining|left)|"
    r"not (?:be )?graduating (?:before|prior to)",
    re.I,
)


def requires_return_to_school(job: Job) -> bool:
    return bool(RETURN_TO_SCHOOL.search(job.description))


# ------------------------------------------------------------------ deadlines

_MONTH_NAMES = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
_MONTHS = {m: i for i, m in enumerate(_MONTH_NAMES, 1)}
_DEADLINE = re.compile(
    r"(?:deadline|apply by|applications? (?:close|closes|are due|due)|"
    r"accepting applications (?:until|through))\W{0,5}(?:is\s+|on\s+)?"
    r"(?:(?P<mon>jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(?P<day>\d{1,2})"
    r"(?:st|nd|rd|th)?(?:,?\s+(?P<year>20\d\d))?|(?P<m>\d{1,2})/(?P<d>\d{1,2})/(?P<y>20\d\d))",
    re.I,
)


def find_deadline(text: str, today: date) -> date | None:
    m = _DEADLINE.search(text or "")
    if not m:
        return None
    try:
        if m.group("mon"):
            month, day = _MONTHS[m.group("mon").lower()[:3]], int(m.group("day"))
            year = int(m.group("year")) if m.group("year") else today.year
            found = date(year, month, day)
            if not m.group("year") and found < today:
                found = date(year + 1, month, day)  # "Jan 15" seen in December means next year
            return found
        return date(int(m.group("y")), int(m.group("m")), int(m.group("d")))
    except ValueError:
        return None


# ------------------------------------------------------------------ degree


def degree_mismatch(job: Job, degree: str) -> bool:
    """The posting lists degrees and yours isn't one of them."""
    return bool(job.degrees and degree and degree not in job.degrees)


def check(job: Job, candidate: CandidateConfig, today: date) -> str:
    """Fill job.flags and job.deadline. Returns a blocking reason ('' if none)."""
    flags = visa_flags(job)
    graduation = parse_graduation(candidate.graduation)
    if requires_return_to_school(job):
        ends = [b[1] for b in (term_bounds(t) for t in job.terms) if b]
        if graduation and ends and graduation <= max(ends):
            flags.append("requires returning to school, but you graduate by then")
        else:
            flags.append("requires returning to school (check your dates)")
    if starts_after_graduation(job, graduation):
        flags.append("term starts after your graduation")
    if degree_mismatch(job, candidate.degree):
        flags.append(f"lists degrees: {', '.join(job.degrees)}")
    job.deadline = find_deadline(job.description, today)
    job.flags = flags
    if job.deadline and job.deadline < today:
        return "deadline passed"
    return visa_blocker(flags, candidate)
