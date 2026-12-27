"""Load config/jobagent.toml into typed settings."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_SIMPLIFY_URL = (
    "https://raw.githubusercontent.com/SimplifyJobs/New-Grad-Positions/dev/"
    ".github/scripts/listings.json"
)


@dataclass
class SearchConfig:
    title_keywords: list[str] = field(
        default_factory=lambda: ["software", "engineer", "developer", "swe"]
    )
    # At least one of these must also appear (e.g. "intern" for internship searches).
    require_title_keywords: list[str] = field(default_factory=list)
    exclude_title_keywords: list[str] = field(
        default_factory=lambda: ["senior", "sr.", "staff", "principal", "lead", "manager"]
    )
    max_years_experience: int = 1
    simplify_categories: list[str] = field(
        default_factory=lambda: ["Software", "Software Engineering"]
    )
    skip_already_applied: bool = True  # duplicate guard
    hn_keywords: list[str] = field(
        default_factory=lambda: ["new grad", "new-grad", "entry level", "entry-level", "junior"]
    )


@dataclass
class TimingConfig:
    timezone: str = "America/Los_Angeles"
    run_hour: int = 7


@dataclass
class SourcesConfig:
    simplify_new_grad: bool = True  # read the SimplifyJobs list(s) for your candidate type
    simplify_listings_url: str = DEFAULT_SIMPLIFY_URL
    simplify_urls: list[str] = field(default_factory=list)  # set by [candidate]; overrides above
    hn_who_is_hiring: bool = True


WORK_AUTHORIZATION = (
    "us-citizen",
    "permanent-resident",
    "f1-opt",
    "f1-stem-opt",
    "f1-cpt",
    "h1b",
    "other",
)


@dataclass
class CandidateConfig:
    """Who is searching. Expands into [search] defaults (see presets.py)."""

    type: str = "new-grad"  # internship | co-op | new-grad | masters | phd | recent-grad
    role_families: list[str] = field(default_factory=lambda: ["software"])
    degree: str = ""  # Bachelor's | Master's | PhD | Associate's | MBA (default from type)
    graduation: str = ""  # YYYY-MM, expected or actual
    terms: list[str] = field(default_factory=list)  # internships, e.g. ["Summer 2027"]
    needs_sponsorship: bool = False  # now or in the future (H-1B etc.)
    work_authorization: str = "us-citizen"


@dataclass
class SkillConfig:
    """Switches for sources the skill reads itself. The CLI only passes these through."""

    yc_jobs: bool = True
    wellfound: bool = True
    part_time_roles: bool = False
    follow_ups: bool = True


@dataclass
class WatchlistEntry:
    company: str
    ats: str
    token: str


@dataclass
class LocationConfig:
    tier1: list[str] = field(default_factory=lambda: ["Remote"])
    tier2: list[str] = field(default_factory=list)
    outside_country: list[str] = field(
        default_factory=lambda: ["Canada", "United Kingdom", "UK", "London", "India", "Germany"]
    )


@dataclass
class ProfileConfig:
    graduation_years: list[int] = field(default_factory=list)
    skills: list[str] = field(default_factory=list)


@dataclass
class ScreenConfig:
    exclude: dict[str, list[str]] = field(default_factory=dict)
    gray: dict[str, list[str]] = field(default_factory=dict)
    exclude_companies: list[str] = field(default_factory=list)
    gray_companies: dict[str, str] = field(default_factory=dict)


@dataclass
class TrackerConfig:
    backend: str = "csv"  # "csv" or "gsheets"
    path: str = "applications.csv"
    sheet_id: str = ""  # gsheets: the long id in the sheet's URL
    credentials_file: str = ""  # gsheets: service-account JSON (keep it out of git)
    worksheet: str = ""  # gsheets: tab name; default is the first tab
    follow_up_after_days: int = 14
    second_nudge_after_days: int = 14
    ghost_after_days: int = 45


@dataclass
class AIConfig:
    """Optional AI model for ranking and tailoring. Any provider works; "none" keeps it offline."""

    provider: str = "none"  # none | claude | openai | gemini | ollama
    model: str = ""  # blank = the provider's default in jobagent.ai.providers.DEFAULT_MODELS
    api_key_env: str = ""  # blank = the provider's usual variable, e.g. OPENAI_API_KEY
    base_url: str = ""  # ollama (or an OpenAI-compatible server); blank = the default
    rank_top: int = 15  # how many digest roles `digest --ai` re-ranks
    max_output_tokens: int = 8000


AI_PROVIDERS = ("none", "claude", "openai", "gemini", "ollama")


@dataclass
class WatchConfig:
    """`jobagent watch`: remembers which postings it has already shown you."""

    seen_file: str = "config/watch-seen.json"  # git-ignored
    # Boards jobagent can't read (iCIMS, Oracle, custom sites): "Company | careers URL".
    # Each run lists them so they're checked by hand or by the skill's browser.
    manual: list[str] = field(default_factory=list)


@dataclass
class Config:
    search: SearchConfig = field(default_factory=SearchConfig)
    timing: TimingConfig = field(default_factory=TimingConfig)
    sources: SourcesConfig = field(default_factory=SourcesConfig)
    candidate: CandidateConfig = field(default_factory=CandidateConfig)
    skill: SkillConfig = field(default_factory=SkillConfig)
    watchlist: list[WatchlistEntry] = field(default_factory=list)
    locations: LocationConfig = field(default_factory=LocationConfig)
    profile: ProfileConfig = field(default_factory=ProfileConfig)
    screen: ScreenConfig = field(default_factory=ScreenConfig)
    tracker: TrackerConfig = field(default_factory=TrackerConfig)
    ai: AIConfig = field(default_factory=AIConfig)
    watch: WatchConfig = field(default_factory=WatchConfig)


def _build(cls: type, data: dict[str, Any] | None) -> Any:
    data = data or {}
    known = set(cls.__dataclass_fields__)
    unknown = set(data) - known
    if unknown:
        raise ValueError(f"Unknown keys in [{cls.__name__}]: {', '.join(sorted(unknown))}")
    return cls(**data)


def config_from_dict(raw: dict[str, Any]) -> Config:
    from jobagent.presets import CANDIDATE_PRESETS, expand

    candidate = _build(CandidateConfig, raw.get("candidate"))
    if candidate.work_authorization not in WORK_AUTHORIZATION:
        raise ValueError(f"work_authorization must be one of {', '.join(WORK_AUTHORIZATION)}")
    search_raw = dict(raw.get("search") or {})
    sources_raw = dict(raw.get("sources") or {})
    profile_raw = dict(raw.get("profile") or {})
    if "candidate" in raw:
        expanded = expand(candidate.type, candidate.role_families)
        search_raw = {**expanded.values, **search_raw}  # explicit [search] keys win
        sources_raw.setdefault("simplify_urls", expanded.simplify_urls)
        preset = CANDIDATE_PRESETS[candidate.type]
        candidate.degree = candidate.degree or preset.default_degree
        if candidate.graduation and "graduation_years" not in profile_raw:
            year = int(candidate.graduation[:4])
            back = preset.graduated_lookback_years
            profile_raw["graduation_years"] = list(range(year - back, year + 1))
    watchlist = [_build(WatchlistEntry, entry) for entry in raw.get("watchlist", [])]
    for entry in watchlist:
        if entry.ats not in {"greenhouse", "lever", "ashby", "workday"}:
            raise ValueError(f"Unsupported ATS {entry.ats!r} for {entry.company}")
    ai = _build(AIConfig, raw.get("ai"))
    if ai.provider not in AI_PROVIDERS:
        raise ValueError(f"[ai] provider must be one of {', '.join(AI_PROVIDERS)}")
    return Config(
        ai=ai,
        watch=_build(WatchConfig, raw.get("watch")),
        search=_build(SearchConfig, search_raw),
        timing=_build(TimingConfig, raw.get("timing")),
        sources=_build(SourcesConfig, sources_raw),
        candidate=candidate,
        skill=_build(SkillConfig, raw.get("skill")),
        watchlist=watchlist,
        locations=_build(LocationConfig, raw.get("locations")),
        profile=_build(ProfileConfig, profile_raw),
        screen=_build(ScreenConfig, raw.get("screen")),
        tracker=_build(TrackerConfig, raw.get("tracker")),
    )


def load_config(path: str | Path) -> Config:
    with open(path, "rb") as handle:
        return config_from_dict(tomllib.load(handle))
