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
    simplify_new_grad: bool = True
    simplify_listings_url: str = DEFAULT_SIMPLIFY_URL
    hn_who_is_hiring: bool = True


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
class Config:
    search: SearchConfig = field(default_factory=SearchConfig)
    timing: TimingConfig = field(default_factory=TimingConfig)
    sources: SourcesConfig = field(default_factory=SourcesConfig)
    skill: SkillConfig = field(default_factory=SkillConfig)
    watchlist: list[WatchlistEntry] = field(default_factory=list)
    locations: LocationConfig = field(default_factory=LocationConfig)
    profile: ProfileConfig = field(default_factory=ProfileConfig)
    screen: ScreenConfig = field(default_factory=ScreenConfig)
    tracker: TrackerConfig = field(default_factory=TrackerConfig)


def _build(cls: type, data: dict[str, Any] | None) -> Any:
    data = data or {}
    known = set(cls.__dataclass_fields__)
    unknown = set(data) - known
    if unknown:
        raise ValueError(f"Unknown keys in [{cls.__name__}]: {', '.join(sorted(unknown))}")
    return cls(**data)


def config_from_dict(raw: dict[str, Any]) -> Config:
    watchlist = [_build(WatchlistEntry, entry) for entry in raw.get("watchlist", [])]
    for entry in watchlist:
        if entry.ats not in {"greenhouse", "lever", "ashby"}:
            raise ValueError(f"Unsupported ATS {entry.ats!r} for {entry.company}")
    return Config(
        search=_build(SearchConfig, raw.get("search")),
        timing=_build(TimingConfig, raw.get("timing")),
        sources=_build(SourcesConfig, raw.get("sources")),
        skill=_build(SkillConfig, raw.get("skill")),
        watchlist=watchlist,
        locations=_build(LocationConfig, raw.get("locations")),
        profile=_build(ProfileConfig, raw.get("profile")),
        screen=_build(ScreenConfig, raw.get("screen")),
        tracker=_build(TrackerConfig, raw.get("tracker")),
    )


def load_config(path: str | Path) -> Config:
    with open(path, "rb") as handle:
        return config_from_dict(tomllib.load(handle))
