"""Exact filters: date window, role match, dedupe, values screen, location tier."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from jobagent.config import LocationConfig, ScreenConfig, SearchConfig
from jobagent.models import Job

# ---------------------------------------------------------------- date window


def since_last_run(
    now: datetime, timezone: str = "America/Los_Angeles", run_hour: int = 7
) -> datetime:
    """Start of the window for a weekday-morning digest.

    Tuesday to Friday: the last 24 hours. Monday: since Friday's run, so the weekend is covered.
    """
    local = now.astimezone(ZoneInfo(timezone))
    if local.weekday() == 0:  # Monday
        friday = (local - timedelta(days=3)).date()
        return datetime.combine(friday, time(run_hour), tzinfo=ZoneInfo(timezone))
    return now - timedelta(hours=24)


def in_window(job: Job, since: datetime) -> bool:
    """Jobs with no date are kept (and reported as 'date unknown') rather than guessed away."""
    return job.posted_at is None or job.posted_at >= since


# ---------------------------------------------------------------- role match

_YEARS = re.compile(
    r"(\d{1,2})\s*(?:\+|plus)?\s*(?:-|to|\u2013)?\s*(?:\d{1,2})?\s*\+?\s*years?(?:'|\u2019)?\s+"
    r"(?:of\s+)?(?:\w+\s+){0,3}?(?:experience|exp\b)",
    re.IGNORECASE,
)


def required_years(text: str) -> int | None:
    """Smallest 'N years of experience' figure in the text, or None if none is stated."""
    found = [int(m.group(1)) for m in _YEARS.finditer(text or "")]
    return min(found) if found else None


def _keyword_in(keyword: str, text: str) -> bool:
    """Short keywords ("ml", "ai", "ux", "sre") must be whole words; longer ones may be stems."""
    keyword = keyword.lower()
    return _word_in(keyword, text) if len(keyword) <= 3 else keyword in text


def title_matches(title: str, search: SearchConfig) -> bool:
    """The title part of matches_role, for deciding which postings are worth reading in full."""
    return matches_role(Job(source="", company="", title=title, url=""), search)


def matches_role(job: Job, search: SearchConfig) -> bool:
    title = job.title.lower()
    if search.title_keywords and not any(_keyword_in(k, title) for k in search.title_keywords):
        return False
    # Whole words here, so "intern" doesn't match "internal" or "international".
    if search.require_title_keywords and not any(
        _word_in(k.lower(), title) for k in search.require_title_keywords
    ):
        return False
    if any(_word_in(k.lower(), title) for k in search.exclude_title_keywords):
        return False
    years = required_years(job.description)
    return years is None or years <= search.max_years_experience


def _word_in(keyword: str, text: str) -> bool:
    return re.search(rf"(?<![a-z]){re.escape(keyword)}(?![a-z])", text) is not None


# ---------------------------------------------------------------- dedupe

_COMPANY_SUFFIX = re.compile(r"\b(inc|llc|ltd|corp|corporation|co|company|technologies)\b\.?")
_LEVEL_ONE = re.compile(r"\s+(i|1)$")  # "Software Engineer I" == "Software Engineer"
_TITLE_NOISE = re.compile(
    r"\b(20\d\d|new grad(uate)?s?|entry[- ]level|early career|university grad(uate)?|"
    r"remote|hybrid|onsite|us|usa)\b"
)
_NON_ALNUM = re.compile(r"[^a-z0-9]+")


def normalize_company(name: str) -> str:
    name = _COMPANY_SUFFIX.sub(" ", name.lower())
    return _NON_ALNUM.sub(" ", name).strip()


def normalize_title(title: str) -> str:
    title = _TITLE_NOISE.sub(" ", title.lower())
    title = _NON_ALNUM.sub(" ", title).strip()
    return _LEVEL_ONE.sub("", title)


def normalize_url(url: str) -> str:
    """Compare links without tracking parameters, fragments, scheme or trailing slashes."""
    url = url.strip().lower().split("#", 1)[0].split("?", 1)[0]
    url = re.sub(r"^https?://(www\.)?", "", url)
    return url.rstrip("/")


def job_key(company: str, title: str) -> tuple[str, str]:
    return normalize_company(company), normalize_title(title)


@dataclass
class AppliedIndex:
    """What the tracker already holds, for the duplicate guard."""

    keys: set[tuple[str, str]] = field(default_factory=set)
    urls: set[str] = field(default_factory=set)

    def match(self, job: Job) -> str:
        """Why this job counts as already applied ('' if it doesn't)."""
        if job.url and normalize_url(job.url) in self.urls:
            return "same link"
        if job_key(job.company, job.title) in self.keys:
            return "same company and role (likely a repost)"
        return ""


def dedupe(jobs: Iterable[Job], applied: AppliedIndex | None = None) -> list[Job]:
    """Merge the same role seen on several sources; flag roles already in the tracker.

    Flagging (``already_applied`` / ``duplicate_reason``) happens here; the digest decides
    whether to skip flagged roles (the default) or show them with a penalty.
    """
    applied = applied or AppliedIndex()
    merged: dict[tuple[str, str], Job] = {}
    for job in jobs:
        key = job_key(job.company, job.title)
        if key in merged:
            existing = merged[key]
            if job.source not in existing.also_seen_on and job.source != existing.source:
                existing.also_seen_on.append(job.source)
            if existing.posted_at is None or (job.posted_at and job.posted_at < existing.posted_at):
                existing.posted_at = job.posted_at
            if len(job.description) > len(existing.description):
                existing.description = job.description  # keep the fullest description
            continue
        job.duplicate_reason = applied.match(job)
        job.already_applied = bool(job.duplicate_reason)
        merged[key] = job
    return list(merged.values())


# ---------------------------------------------------------------- values screen


def apply_screen(job: Job, screen: ScreenConfig) -> str:
    """Return '', 'excluded: <reason>' or 'gray: <reason>' and store it on the job.

    This is a keyword pre-screen. The skill still reviews each company's core business.
    """
    company = normalize_company(job.company)
    if company in {normalize_company(c) for c in screen.exclude_companies}:
        job.screen = "excluded: company list"
        return job.screen
    for name, reason in screen.gray_companies.items():
        if normalize_company(name) == company:
            job.screen = f"gray: {reason}"
            return job.screen
    haystack = f"{job.company} {job.title} {job.description}".lower()
    for reason, words in screen.exclude.items():
        if any(_word_in(w.lower(), haystack) for w in words):
            job.screen = f"excluded: {reason}"
            return job.screen
    for reason, words in screen.gray.items():
        if any(_word_in(w.lower(), haystack) for w in words):
            job.screen = f"gray: {reason}"
            return job.screen
    job.screen = ""
    return job.screen


# ---------------------------------------------------------------- location tier


def location_tier(job: Job, locations: LocationConfig) -> int:
    """1 = first choice, 2 = second choice, 3 = elsewhere in the country, 4 = outside it."""
    places = [p.lower() for p in job.locations] or [""]
    remote_ok = job.remote and _any_match(["remote"], locations.tier1)
    if remote_ok or any(_matches_place(p, locations.tier1) for p in places):
        tier = 1
    elif any(_matches_place(p, locations.tier2) for p in places):
        tier = 2
    elif places != [""] and all(_matches_place(p, locations.outside_country) for p in places):
        tier = 4
    else:
        tier = 3
    job.location_tier = tier
    return tier


def _matches_place(place: str, patterns: list[str]) -> bool:
    for pattern in patterns:
        p = pattern.lower()
        # Short tokens such as state codes ("CA", "NY") must match as a whole word.
        if len(p) <= 3:
            if re.search(rf"(?<![a-z]){re.escape(p)}(?![a-z])", place):
                return True
        elif p in place:
            return True
    return False


def _any_match(words: list[str], patterns: list[str]) -> bool:
    return any(_matches_place(w, patterns) for w in words)
