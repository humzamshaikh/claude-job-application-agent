from __future__ import annotations

from datetime import UTC, datetime

import pytest

from jobagent import filters
from jobagent.config import LocationConfig, ScreenConfig, SearchConfig
from jobagent.models import Job


def job(**kw) -> Job:
    base = {"source": "test", "company": "Acme", "title": "Software Engineer", "url": "u"}
    base.update(kw)
    return Job(**base)


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        # Wednesday 7:30 PT -> last 24 hours
        (datetime(2026, 12, 16, 15, 30, tzinfo=UTC), datetime(2026, 12, 15, 15, 30, tzinfo=UTC)),
        # Monday 7:30 PT -> Friday 7:00 PT (15:00 UTC)
        (datetime(2026, 12, 21, 15, 30, tzinfo=UTC), datetime(2026, 12, 18, 15, 0, tzinfo=UTC)),
    ],
)
def test_since_last_run(now, expected):
    assert filters.since_last_run(now, "America/Los_Angeles", 7) == expected


def test_in_window_keeps_undated():
    since = datetime(2026, 12, 15, tzinfo=UTC)
    assert filters.in_window(job(posted_at=None), since)
    assert not filters.in_window(job(posted_at=datetime(2026, 12, 1, tzinfo=UTC)), since)


@pytest.mark.parametrize(
    ("text", "years"),
    [
        ("Requires 5+ years of backend experience.", 5),
        ("0-1 years of experience preferred", 0),
        ("2 to 4 years professional experience", 2),
        ("3 years' experience with Python", 3),
        ("Founded 10 years ago. No experience needed.", None),
        ("", None),
    ],
)
def test_required_years(text, years):
    assert filters.required_years(text) == years


def test_matches_role():
    search = SearchConfig(max_years_experience=1)
    assert filters.matches_role(job(), search)
    assert not filters.matches_role(job(title="Senior Software Engineer"), search)
    assert not filters.matches_role(job(title="Sr. Software Engineer"), search)
    assert not filters.matches_role(job(title="Account Executive"), search)
    assert not filters.matches_role(job(description="Requires 3+ years of experience"), search)
    # "lead" as a whole word only: "Leadership" in a title shouldn't block it
    assert filters.matches_role(job(title="Software Engineer, Leadership Program"), search)


def test_normalization():
    assert filters.normalize_company("Contoso Cloud Inc.") == filters.normalize_company(
        "contoso cloud"
    )
    assert filters.normalize_title("Software Engineer, New Grad 2027") == "software engineer"
    assert filters.normalize_title("Software Engineer - Remote (US)") == "software engineer"


def test_dedupe_merges_sources_and_flags_applied():
    a = job(
        source="simplify",
        company="Contoso Cloud Inc.",
        title="Associate Software Engineer",
        posted_at=datetime(2026, 12, 20, tzinfo=UTC),
    )
    b = job(
        source="lever:contoso",
        company="Contoso Cloud",
        title="Associate Software Engineer",
        posted_at=datetime(2026, 12, 19, tzinfo=UTC),
    )
    c = job(company="Other", title="Software Engineer")
    applied = filters.AppliedIndex(keys={("contoso cloud", "associate software engineer")})
    out = filters.dedupe([a, b, c], applied=applied)
    assert len(out) == 2
    merged = out[0]
    assert merged.also_seen_on == ["lever:contoso"]
    assert merged.posted_at == datetime(2026, 12, 19, tzinfo=UTC)  # earliest date kept
    assert merged.already_applied and not out[1].already_applied


def test_duplicate_guard_matches_link_or_repost():
    index = filters.AppliedIndex(
        keys={("acme", "software engineer")},
        urls={filters.normalize_url("https://jobs.example.com/acme/123?utm_source=x")},
    )
    # Same link with different tracking params and scheme
    assert (
        index.match(job(company="Other", url="http://www.jobs.example.com/acme/123/"))
        == "same link"
    )
    # Repost under a new link, with level/new-grad noise in the title
    repost = job(company="Acme, Inc.", title="Software Engineer I - New Grad 2027", url="new")
    assert "repost" in index.match(repost)
    # Different role at the same company is not a duplicate
    assert index.match(job(company="Acme", title="Software Engineer II", url="x")) == ""


def test_screen():
    screen = ScreenConfig(
        exclude={"gambling": ["casino", "sportsbook"]},
        gray={"ad-tech": ["adtech"]},
        exclude_companies=["Bad Co"],
        gray_companies={"Example Bank": "interest-based lending"},
    )
    assert filters.apply_screen(job(company="Bad Co LLC"), screen) == "excluded: company list"
    assert (
        filters.apply_screen(job(company="Example Bank"), screen) == "gray: interest-based lending"
    )
    assert (
        filters.apply_screen(job(description="Our sportsbook app"), screen) == "excluded: gambling"
    )
    assert filters.apply_screen(job(description="An adtech platform"), screen) == "gray: ad-tech"
    # whole words only: "casinos" vs "occasion" style false positives
    assert filters.apply_screen(job(description="on occasion we travel"), screen) == ""


def test_location_tier():
    locs = LocationConfig(
        tier1=["Remote", "California", "CA"],
        tier2=["NY", "Texas"],
        outside_country=["Canada", "Toronto"],
    )
    assert filters.location_tier(job(locations=["San Diego, CA"]), locs) == 1
    assert filters.location_tier(job(locations=["Remote in USA"], remote=True), locs) == 1
    assert filters.location_tier(job(locations=["New York, NY"]), locs) == 2
    assert filters.location_tier(job(locations=["Toronto, Canada"]), locs) == 4
    assert filters.location_tier(job(locations=["Chicago, IL"]), locs) == 3
    # "CA" must not match inside "Canada" or "Chicago"
    assert filters.location_tier(job(locations=["Vancouver, Canada"]), locs) == 4
