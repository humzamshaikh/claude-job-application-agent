from __future__ import annotations

from jobagent.config import WatchlistEntry
from jobagent.fetchers import (
    fetch_ashby,
    fetch_greenhouse,
    fetch_hn_who_is_hiring,
    fetch_lever,
    fetch_watchlist,
    parse_simplify,
)
from jobagent.fetchers._util import strip_html

from .conftest import NOW, load


def test_simplify_keeps_active_visible_wanted_categories():
    jobs = parse_simplify(load("simplify_listings.json"), ["Software"])
    companies = {j.company for j in jobs}
    assert "Closed Co" not in companies  # inactive
    assert "Chip Co" not in companies  # Hardware category
    assert "Northwind Payments" in companies
    contoso = next(j for j in jobs if j.company.startswith("Contoso"))
    assert contoso.remote is True
    assert contoso.posted_at is not None and contoso.posted_at.year == 2026


def test_greenhouse_prefers_first_published_and_strips_html(fake_http):
    jobs = fetch_greenhouse("Northwind Payments", "northwind", fetch=fake_http)
    assert [j.date_kind for j in jobs] == ["posted", "updated"]
    assert "<p>" not in jobs[0].description and "Kubernetes" in jobs[0].description
    assert jobs[0].locations == ["San Francisco, California, United States"]


def test_lever_converts_ms_epoch_and_remote(fake_http):
    (job,) = fetch_lever("Litware", "litware", fetch=fake_http)
    assert job.remote and job.posted_at is not None and job.posted_at.day == 20
    assert job.category == "Full-time"


def test_ashby_skips_unlisted(fake_http):
    jobs = fetch_ashby("Tailspin Labs", "tailspin", fetch=fake_http)
    assert [j.url for j in jobs] == ["https://example.com/ashby/as1"]


def test_watchlist_reports_bad_board_and_continues(fake_http):
    entries = [
        WatchlistEntry("Moved Co", "lever", "movedco"),
        WatchlistEntry("Litware", "lever", "litware"),
    ]
    jobs, errors = fetch_watchlist(entries, fetch=fake_http)
    assert len(jobs) == 1
    assert len(errors) == 1 and "Moved Co" in errors[0] and "404" in errors[0]


def test_hn_parses_company_role_location_and_filters(fake_http):
    since = NOW.replace(day=18)
    jobs = fetch_hn_who_is_hiring(["junior", "entry level"], since=since, fetch=fake_http)
    assert [(j.company, j.title) for j in jobs] == [("Litware", "Junior Full-Stack Engineer")]
    assert jobs[0].remote
    assert fake_http.calls[1].endswith("items/999")  # newest thread chosen


def test_strip_html_handles_double_escaping():
    assert strip_html("&lt;p&gt;Hi &amp;amp; bye&lt;/p&gt;") == "Hi & bye"
