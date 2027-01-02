"""The yes/no checks. A job is dropped only when a check is certain.

Anything doubtful is kept and marked unsure, with the line that caused it, for the digest run to
read. Missing a good job is worse than reading one more posting.
"""

import datetime as dt
import re

from . import identity, places
from .config import DEGREES

# ---------- roles ----------
ALIASES = {
    "software engineer": r"software\W*(dev(elopment)?\W*)?engineer|software\W*develop|\bswe\b|"
    r"\bsde\b|software\W*programmer",
    "full stack": r"full\W*stack",
    "backend": r"back\W*end",
    "frontend": r"front\W*end",
    "machine learning": r"machine\W*learning|\bml\b",
    "ai engineer": r"\bai\b.*engineer",
    "qa": r"\bqa\b|\bsdet\b|quality assurance|test automation",
    "devops": r"dev\W?ops|site reliability|\bsre\b",
}
MAYBE_ROLE = re.compile(
    r"member of (the )?technical staff|\bMTS\b|founding engineer|programmer|computer scientist|"
    r"(technology|engineering|technical) [\w ]*(rotation|development program|leadership program)",
    re.I,
)
# Titles that are probably software work, for someone who wants "software engineer".
SOFTWARE_WORK = re.compile(
    r"\bsoftware\b|(?<!business )(?<!job )(?<!estate )(?<!curriculum )(?<!talent )\bdeveloper\b|"
    r"\b(web|mobile|apps?|applications?) develop",
    re.I,
)
TECH_WORD = re.compile(r"engineer|developer|programmer|scientist|analyst", re.I)

STORE_FRONT = re.compile(r"\bfront[ -]?end\b", re.I)
SOFTWARE_HINT = re.compile(TECH_WORD.pattern + r"|software|\bweb\b|\bUI\b|\bdev\b|react", re.I)

# ---------- level ----------
TOO_SENIOR = re.compile(
    r"\b(senior|sr\.?|principal|director|vp|vice president|head of|chief|distinguished)\b|"
    r"(?<!technical )\bstaff\b|\b(engineering|development|software) manager\b|\bmanager,",
    re.I,
)
MAYBE_SENIOR = re.compile(
    r"\b(lead|manager|architect|II|III|IV)\b|\b(engineer|developer) [2345]\b|technical staff", re.I
)
ENTRY = re.compile(
    r"new[- ]?grad|entry[- ]level|early[- ]career|\bjunior\b|\bjr\b|recent grad|university grad|"
    r"campus|\bintern(ship)?s?\b|\bco-?op\b|"
    r"\bassociate\b(?! (director|vp|vice|principal|manager))",
    re.I,
)
WELCOMES_NEW = re.compile(
    r"new[- ]?grad|entry[- ]level|early[- ]career|recent(ly)? grad|"
    r"no (prior |previous )?experience (is )?(required|needed)",
    re.I,
)
INTERN = re.compile(r"\bintern(ship)?s?\b|\bco-?op\b", re.I)
PART_TIME = re.compile(r"part[- ]?time", re.I)
OPTIONAL = re.compile(r"preferred|nice[- ]to[- ]have|a plus|bonus|ideally|desired", re.I)

WORDS = dict(one=1, two=2, three=3, four=4, five=5, six=6, seven=7, eight=8, nine=9, ten=10)
NUMBER = r"\b(\d{1,2}|" + "|".join(WORDS) + r")"
YEARS = re.compile(
    NUMBER + r"\s*\+?\s*(?:\(\d+\)\s*)?(?:(?:-|–|to)\s*\d{1,2}\s*)?\+?\s*(?:or more )?"
    r"(?:years?|yrs?)\b(?P<rest>[^.\n]{0,80})",
    re.I,
)
ABOUT_COMPANY = re.compile(
    r"\b(our|we|we've|we're|company|founded|combined|history|vest(ing)?)\b", re.I
)
MONTHS = dict(jan=1, feb=2, mar=3, apr=4, may=5, jun=6, jul=7, aug=8, sep=9, oct=10, nov=11, dec=12)
SEASONS = dict(spring=(3, 6), summer=(5, 9), fall=(8, 12), autumn=(8, 12), winter=(1, 12))
DATE = re.compile(
    r"(?:\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|spring|summer|fall|autumn|winter)"
    r"[a-z]*\.?,?\s*(?:of\s*)?)?\b(20[23]\d)\b",
    re.I,
)


class Result:
    def __init__(self):
        self.failed = None  # the name of the check that dropped the job
        self.line = ""  # the text that caused it
        self.unsure = []  # things for the digest run to settle
        self.notes = []  # things worth telling the person

    def fail(self, what, line=""):
        self.failed, self.line = what, _tidy(line)
        return self

    def ask(self, what, line=""):
        self.unsure.append(what + (f': "{_tidy(line)}"' if line else ""))


def _tidy(line, size=200):
    return " ".join((line or "").split())[:size]


def sentences(text):
    return [
        s
        for s in re.split(r"[\n•]|(?<=[.;!?])(?<!U\.S\.)(?<!e\.g\.)(?<!i\.e\.)\s", text or "")
        if s.strip()
    ]


def find(pattern, text):
    """The first whole sentence that matches, or ""."""
    return next((s for s in sentences(text) if re.search(pattern, s, re.I)), "")


def phrase(words):
    """A pattern for a role name from config.json, matching its usual spellings."""
    key = " ".join(re.sub(r"[-_]", " ", words.lower()).split())
    key = {"full stack engineer": "full stack", "back end": "backend", "front end": "frontend"}.get(
        key, key
    )
    if key in ("software engineering", "software developer", "software development"):
        key = "software engineer"
    plain = r"\W*".join(re.escape(w) for w in key.split())
    return ALIASES.get(key) or rf"\b{plain}"


def matches_role(text, roles):
    return any(re.search(phrase(r), text, re.I) for r in roles)


def excludes(text, roles):
    """Like matches_role, but on whole words, so "sales" doesn't drop a Salesforce job."""
    return any(re.search(rf"(?:{phrase(r)})(?:s|es)?\b", text, re.I) for r in roles)


def kind_of(job):
    text = f"{job['title']} {job.get('employment', '')}"
    if PART_TIME.search(text):
        return "part-time"
    if INTERN.search(text) or job.get("list_kind") == "internship":
        return "internship"
    return "full-time"


def during_school(job, kind, grad):
    """Part-time work, or an internship term in the school year before graduation."""
    if not grad:
        return False
    if kind == "part-time":
        return True
    start = dict(winter=1, spring=1, summer=6, fall=9)
    terms = re.findall(
        r"\b(winter|spring|summer|fall) (20\d\d)", " ".join(job.get("terms") or []), re.I
    )
    when = [(int(y), start[t.lower()]) for t, y in terms]
    return bool(when) and all((grad[0] - 1, 9) <= w < grad for w in when)


def experience(text, limit):
    """("fail" | "unsure" | "pass", the line that decided it)."""
    clear, unsure, low, optional = [], [], False, False
    for line in sentences(text):
        if len(line) < 70 and not re.search(r"\d", line):  # looks like a heading
            if OPTIONAL.search(line):
                optional = True
            elif re.search(
                r"require|qualif|minimum|must|you have|you'll need|about|benefit", line, re.I
            ):
                optional = False
        for m in YEARS.finditer(line):
            n = WORDS.get(m.group(1).lower()) or int(m.group(1))
            rest = m.group("rest")
            if n > 15 or re.match(r"\W*(degree|college|university|ago|old|program)", rest, re.I):
                continue
            stated = re.search(r"experience", line, re.I)
            if not stated and not re.match(
                r"['’]?\s*(of|in|with|as|build|develop|work|writ)", rest
            ):
                continue
            if ABOUT_COMPANY.search(line[: m.end() + 20]):
                continue
            if n <= limit:
                low = low or bool(stated)
            elif optional or OPTIONAL.search(line):
                continue
            elif (
                not stated
                or n <= limit + 1
                or re.search(
                    r"\bor\b(?! more)|equivalent|degree|bachelor|master|diploma|typically|up to",
                    line,
                    re.I,
                )
            ):
                unsure.append(line)
            else:
                clear.append(line)
    if clear and not low and not WELCOMES_NEW.search(text):
        return "fail", clear[0]
    return ("unsure", (clear + unsure)[0]) if clear or unsure else ("pass", "")


def graduation(title, text, grad):
    """("fail" | "unsure" | "pass" | "not stated", line) for the one graduation date they have."""
    lines = [title] if re.search(r"grad", title, re.I) else []
    lines += [
        s
        for s in sentences(text)
        if re.search(r"\bgraduat|class of 20", s, re.I)
        and not re.search(r"\b(our founders|we graduated|y ?combinator|yc)\b", s, re.I)
    ]
    first, last, source, open_ended = None, None, "", False
    for line in lines:
        for word, year in DATE.findall(line):
            word, year = word.lower(), int(year)
            if word[:3] in MONTHS and word not in SEASONS:
                lo = hi = (year, MONTHS[word[:3]])
            else:
                a, b = SEASONS.get(word, (1, 12))
                lo, hi = (year, a), (year, b)
            first, last = min(first or lo, lo), max(last or hi, hi)
            source = source or line
        if re.search(r"\b(by|before|no later than|or earlier|after|since|or later)\b", line, re.I):
            open_ended = True
    if not first:
        return "not stated", ""
    if first <= grad <= last:
        return "pass", ""
    gap = (grad[0] - last[0]) * 12 + grad[1] - last[1] if last < grad else 0
    gap = gap or (first[0] - grad[0]) * 12 + first[1] - grad[1]
    return ("unsure" if open_ended or gap <= 12 else "fail"), source


def yearly_pay(text):
    """The highest yearly pay named in the text, or None."""
    found = [
        int(n.replace(",", "")) for n in re.findall(r"\$\s?(\d{2,3},\d{3})(?![\d,])", text or "")
    ]
    found += [int(n) * 1000 for n in re.findall(r"\$\s?(\d{2,3})\s?[kK]\b", text or "")]
    return max(found) if found else None


# ---------- the checks, in order ----------
def _role(job, cfg, out):
    title, roles = job["title"], cfg["roles"]
    category = (job.get("category") or "").lower()
    if matches_role(title, roles["include"]):
        if excludes(title, roles["exclude"]):
            out.ask("role: the title also has a word you exclude")
        elif STORE_FRONT.search(title) and not SOFTWARE_HINT.search(title):
            out.ask('role: "front end" can also mean a store checkout job')
    elif excludes(title, roles["exclude"]):
        out.fail("role")
    elif MAYBE_ROLE.search(title) or job.get("role_in_text"):
        out.ask("role: the title doesn't say what the work is")
    elif matches_role("software engineer", roles["include"]) and (
        SOFTWARE_WORK.search(title) or category.startswith("software") and TECH_WORD.search(title)
    ):
        out.ask("role: looks like software work, but the title doesn't match your roles")
    else:
        out.fail("role")


def _level(job, cfg, out):
    title, limit = job["title"], cfg["candidate"]["max_years_experience"]
    if limit >= 5:
        return
    if TOO_SENIOR.search(title) and not matches_role(
        TOO_SENIOR.search(title).group(0), cfg["roles"]["include"]
    ):
        if ENTRY.search(title):
            out.ask("level: the title mixes senior and entry-level words")
        else:
            out.fail("seniority")
    elif MAYBE_SENIOR.search(title):
        out.ask("level: the title doesn't settle it")


def _job_type(job, cfg, out):
    job["kind"] = kind_of(job)
    if job["kind"] not in cfg["job_types"]:
        out.fail("job type")


def _location(job, cfg, out):
    where = cfg["locations"]
    if cfg["locations_during_school"] and during_school(job, job["kind"], cfg["candidate"]["grad"]):
        where = cfg["locations_during_school"]
    verdict, note = places.judge(job["locations"], job["title"], where)
    if verdict is False:
        out.fail("location", "; ".join(job["locations"]))
    elif verdict is None:
        out.ask("location: can't place it", "; ".join(job["locations"]))
    if note:
        out.notes.append(note)


def _degree(job, cfg, out):
    mine = DEGREES.index(cfg["candidate"]["degree"])
    levels = {"associate": 2, "bachelor": 3, "master": 4, "phd": 5, "ph.d": 5, "mba": 4}
    listed = [levels[w] for d in job.get("degrees") or [] for w in levels if w in d.lower()]
    if listed and min(listed) > mine:
        out.fail("degree", "asks for " + " or ".join(job["degrees"]))
        return
    title, text = job["title"], job["text"]
    if mine < 4:
        advanced = r"\bph\.?d\b|\bmaster['’]?s\b|\bM\.?S\.?c?\b(?= (degree|student|intern))"
        if re.search(advanced, title, re.I):
            if re.search(r"bachelor|\bBS\b|undergrad", title, re.I):
                return
            out.fail("degree", title)
            return
        line = find(r"(\bph\.?d|\bmaster['’]?s)( degree)?[^.\n]{0,40}\brequired\b", text)
        lower_ok = re.search(r"bachelor|\bB\.?[SA]\.?\b|undergrad", text)
        if line and not lower_ok:
            if ENTRY.search(title) or re.search(
                r"preferred|not required|a plus|\bor\b|equivalent", line, re.I
            ):
                out.ask("degree", line)
            else:
                out.fail("degree", line)
    if mine < 3:
        line = find(r"bachelor['’]?s?( degree)?[^.\n]{0,40}\brequired\b", text)
        if line:
            out.ask("degree", line)


NOT_READ = "requirements not read"


def _clearance(job, cfg, out):
    who, title, text = cfg["candidate"], job["title"], job["text"]
    if who["has_clearance"] is not True:
        rule_out = out.fail if who["has_clearance"] is False else out.ask  # None: not said
        line = find(
            r"(active|current)\s+[^.\n]{0,30}clearance[^.\n]{0,30}(required|is a must)|"
            r"must (currently )?(hold|possess)[^.\n]{0,50}clearance",
            text,
        )
        soft = r"\bnot\b|obtain|eligib|preferred|\bor\b|ability"
        if re.search(r"TS/SCI|\bpoly(graph)?\b|\bcleared\b", title, re.I):
            rule_out("clearance", title)
            return
        if line and not re.search(soft, line, re.I):
            rule_out("clearance", line)
            return
        if line:
            out.ask("clearance", line)
    if who["us_citizen"] is not True:
        listed = "citizenship is required" in (job.get("sponsorship") or "").lower()
        line = find(
            r"must be (an? )?(U\.?S\.?|united states) citizen|"
            r"(U\.?S\.?|united states) citizenship (is )?required|"
            r"(obtain|eligible for)[^.\n]{0,40}clearance",
            text,
        )
        if not (listed or line):
            return
        certain = who["us_citizen"] is False and (
            listed or not re.search(r"\bor\b|preferred|resident", line, re.I)
        )
        if certain:
            out.fail("citizenship", line or "the list says US citizenship is required")
        else:
            out.ask("citizenship", line or "the list says US citizenship is required")


def _sponsorship(job, cfg, out):
    if not cfg["candidate"]["needs_sponsorship"]:
        return
    listed = (job.get("sponsorship") or "").lower()
    no = (
        r"(not|unable to|cannot|can't|won't|doesn['’]t)[^.\n]{0,40}\bsponsor|"
        r"no (visa )?sponsorship|"
        r"without[^.\n]{0,60}sponsorship|sponsorship[^.\n]{0,30}(not|un)\s?"
        r"(available|offered|provided)"
    )
    line = find(no, job["text"])
    if "not offer sponsorship" in listed:
        out.fail("sponsorship", "the list says no sponsorship")
    elif line and re.search(r"\b(may|case|some|depend)", line, re.I):
        out.ask("sponsorship", line)
    elif line:
        out.fail("sponsorship", line)
    elif "offers sponsorship" not in listed and not find(r"sponsor", job["text"]):
        out.notes.append("sponsorship not stated")


def _experience(job, cfg, out):
    verdict, line = experience(job["text"], cfg["candidate"]["max_years_experience"])
    if verdict == "fail" and not ENTRY.search(job["title"]):
        out.fail("experience", line)
    elif verdict != "pass":
        out.ask("experience", line)


def _graduation(job, cfg, out):
    grad = cfg["candidate"]["grad"]
    if not grad:
        return
    verdict, line = graduation(job["title"], job["text"], grad)
    if verdict == "fail":
        out.fail("graduation", line)
    elif verdict == "unsure":
        out.ask("graduation", line)
    elif verdict == "not stated" and job["text"] and job["kind"] == "full-time":
        out.notes.append("graduation date not stated")
    today = dt.date.today()
    student = find(r"currently (pursuing|enrolled|studying|working toward)", job["text"])
    if student and grad < (today.year, today.month):
        out.ask("graduation: asks for a current student, and your date has passed", student)
    back = find(
        r"return(ing)? to (school|university|college|(a |your )?(degree|program))|"
        r"(semester|quarter)s? (of school )?(remaining|left)|enrolled[^.\n]{0,60}after the intern",
        job["text"],
    )
    if back and job["kind"] == "internship":
        out.ask("graduation: may need you to return to school afterwards", back)


def _pay(job, cfg, out):
    top = yearly_pay(job["text"]) or yearly_pay(job.get("pay"))
    if cfg["min_yearly_pay"] and top and top < cfg["min_yearly_pay"]:
        out.fail("pay", f"up to ${top:,}")


CHECKS = (
    _role,
    _level,
    _job_type,
    _location,
    _degree,
    _clearance,
    _sponsorship,
    _experience,
    _graduation,
    _pay,
)


def check(job, cfg):
    """Run every check in order and stop at the first certain no."""
    out = Result()
    excluded = {identity.company_key(c) for c in cfg["excluded_companies"]}
    if identity.company_key(job["company"]) in excluded:
        return out.fail("excluded company")
    for function in CHECKS:
        function(job, cfg, out)
        if out.failed:
            return out
    if not job["text"]:
        out.notes.append(NOT_READ)
    return out


# ---------- helpers for ranking ----------
def skills_in(text, skills):
    return [
        s for s in skills if re.search(rf"(?<![\w+#.]){re.escape(s)}(?![\w+#])", text or "", re.I)
    ]


def pay_in(text):
    amount = r"\$\s?\d{2,3}(?:,\d{3}|(?:\.\d\d)?\s?[kK]\b)"
    m = re.search(rf"{amount}(\s*(-|–|—|to)\s*{amount})?", text or "") or re.search(
        r"\$\s?\d{2}(\.\d\d)?(\s*(-|–|—|to)\s*\$?\s?\d{2}(\.\d\d)?)?\s*(/|per |an )\s?h(ou)?r",
        text or "",
    )
    return _tidy(m.group(0)) if m else ""


def is_recent(job, since):
    return bool(job.get("posted")) and job["posted"] >= since


def day(stamp):
    return dt.datetime.fromtimestamp(stamp, dt.timezone.utc).date().isoformat()
