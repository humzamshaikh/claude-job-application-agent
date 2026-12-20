"""Candidate presets and role families.

A preset says *who* is searching (intern, new grad with a BS/MS/PhD, recent grad...). A role
family says *what* they're searching for (software, data, product...). Together they expand
into the [search] settings, which can still be overridden one key at a time.
"""

from __future__ import annotations

from dataclasses import dataclass, field

SIMPLIFY_NEW_GRAD = (
    "https://raw.githubusercontent.com/SimplifyJobs/New-Grad-Positions/dev/"
    ".github/scripts/listings.json"
)
SIMPLIFY_INTERNSHIPS = (
    "https://raw.githubusercontent.com/SimplifyJobs/Summer2027-Internships/dev/"
    ".github/scripts/listings.json"
)


@dataclass(frozen=True)
class RoleFamily:
    name: str
    label: str
    title_keywords: tuple[str, ...]
    simplify_categories: tuple[str, ...] = ()


ROLE_FAMILIES: dict[str, RoleFamily] = {
    f.name: f
    for f in [
        RoleFamily(
            "software",
            "Software engineering",
            ("software", "developer", "swe", "full stack", "full-stack", "backend", "back end",
             "frontend", "front end", "mobile", "ios", "android", "devops", "site reliability",
             "sre", "platform engineer", "web engineer"),
            ("Software", "Software Engineering"),
        ),
        RoleFamily(
            "data",
            "Data science and analytics",
            ("data scientist", "data science", "data analyst", "analytics", "business intelligence",
             "bi analyst", "data engineer", "business analyst"),
            ("AI/ML/Data", "Data Science, AI & Machine Learning"),
        ),
        RoleFamily(
            "ml_ai",
            "Machine learning and AI",
            ("machine learning", "ml", "ai", "artificial intelligence", "deep learning", "nlp",
             "computer vision", "research scientist", "applied scientist", "research engineer"),
            ("AI/ML/Data", "Data Science, AI & Machine Learning"),
        ),
        RoleFamily(
            "product",
            "Product and program management",
            ("product manager", "associate product manager", "apm", "product management",
             "technical program manager", "program manager", "product analyst"),
            ("Product", "Product Management"),
        ),
        RoleFamily(
            "quant",
            "Quant and trading",
            ("quant", "quantitative", "trader", "trading", "quantitative researcher",
             "quantitative developer"),
            ("Quant",),
        ),
        RoleFamily(
            "hardware",
            "Hardware and embedded",
            ("hardware", "embedded", "firmware", "electrical", "fpga", "asic", "silicon",
             "robotics", "mechatronics", "verification engineer"),
            ("Hardware",),
        ),
        RoleFamily(
            "it_security",
            "IT, networking and security",
            ("security", "cybersecurity", "cyber", "it support", "it analyst", "help desk",
             "network", "systems administrator", "sysadmin", "soc analyst", "infrastructure"),
        ),
        RoleFamily(
            "ux",
            "UX and product design",
            ("ux", "ui", "user experience", "product designer", "interaction designer",
             "user research", "ux researcher", "visual designer"),
        ),
    ]
}  # fmt: skip


@dataclass(frozen=True)
class CandidatePreset:
    name: str
    label: str
    simplify_lists: tuple[str, ...]
    require_title_keywords: tuple[str, ...] = ()
    exclude_title_keywords: tuple[str, ...] = ()
    max_years_experience: int = 1
    hn_keywords: tuple[str, ...] = ()
    default_degree: str = "Bachelor's"
    is_internship: bool = False
    graduated_lookback_years: int = 0  # recent grads: count past graduation years as fitting


_SENIOR = ("senior", "sr.", "sr", "staff", "principal", "lead", "manager", "director", "head of")
_INTERN = ("intern", "internship", "co-op", "coop", "apprentice")
_ENTRY_HN = ("new grad", "new-grad", "entry level", "entry-level", "junior", "early career")

CANDIDATE_PRESETS: dict[str, CandidatePreset] = {
    p.name: p
    for p in [
        CandidatePreset(
            "internship",
            "Internship (summer or off-season)",
            ("internships",),
            require_title_keywords=_INTERN,
            exclude_title_keywords=_SENIOR,
            max_years_experience=0,
            hn_keywords=("intern", "internship"),
            is_internship=True,
        ),
        CandidatePreset(
            "co-op",
            "Co-op (multi-month, usually for credit)",
            ("internships",),
            require_title_keywords=("co-op", "coop", "intern", "internship"),
            exclude_title_keywords=_SENIOR,
            max_years_experience=0,
            hn_keywords=("co-op", "coop", "intern"),
            is_internship=True,
        ),
        CandidatePreset(
            "new-grad",
            "New grad, bachelor's",
            ("new-grad",),
            exclude_title_keywords=_SENIOR + _INTERN,
            max_years_experience=1,
            hn_keywords=_ENTRY_HN,
        ),
        CandidatePreset(
            "masters",
            "New grad, master's",
            ("new-grad",),
            exclude_title_keywords=_SENIOR + _INTERN,
            max_years_experience=2,
            hn_keywords=(*_ENTRY_HN, "master's", "ms degree"),
            default_degree="Master's",
        ),
        CandidatePreset(
            "phd",
            "New grad, PhD",
            ("new-grad",),
            exclude_title_keywords=_SENIOR + _INTERN,
            max_years_experience=2,
            hn_keywords=(*_ENTRY_HN, "phd", "research scientist"),
            default_degree="PhD",
        ),
        CandidatePreset(
            "recent-grad",
            "Graduated in the last two years (early career)",
            ("new-grad",),
            exclude_title_keywords=_SENIOR + _INTERN,
            max_years_experience=2,
            hn_keywords=(*_ENTRY_HN, "1-2 years", "0-2 years"),
            graduated_lookback_years=2,
        ),
    ]
}


@dataclass
class ExpandedSearch:
    """What a preset + families expand to (merged under any explicit [search] keys)."""

    values: dict[str, object] = field(default_factory=dict)
    simplify_urls: list[str] = field(default_factory=list)


def expand(candidate_type: str, families: list[str]) -> ExpandedSearch:
    try:
        preset = CANDIDATE_PRESETS[candidate_type]
    except KeyError:
        raise ValueError(
            f"Unknown candidate type {candidate_type!r}; choose from {', '.join(CANDIDATE_PRESETS)}"
        ) from None
    unknown = [f for f in families if f not in ROLE_FAMILIES]
    if unknown:
        raise ValueError(f"Unknown role families {unknown}; choose from {', '.join(ROLE_FAMILIES)}")
    chosen = [ROLE_FAMILIES[f] for f in families or ["software"]]
    title_keywords = sorted({k for f in chosen for k in f.title_keywords})
    # A family without a SimplifyJobs category (design, IT) means: don't filter by category,
    # rely on title keywords instead.
    categories: list[str] = []
    if all(f.simplify_categories for f in chosen):
        categories = sorted({c for f in chosen for c in f.simplify_categories})
    urls = [SIMPLIFY_INTERNSHIPS if name == "internships" else SIMPLIFY_NEW_GRAD
            for name in preset.simplify_lists]  # fmt: skip
    return ExpandedSearch(
        values={
            "title_keywords": title_keywords,
            "require_title_keywords": list(preset.require_title_keywords),
            "exclude_title_keywords": list(preset.exclude_title_keywords),
            "max_years_experience": preset.max_years_experience,
            "simplify_categories": categories,
            "hn_keywords": list(preset.hn_keywords),
        },
        simplify_urls=urls,
    )
