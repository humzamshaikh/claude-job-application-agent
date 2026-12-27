"""Workday boards, finding a company's board, and the company watch."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import pytest

from jobagent.config import Config, WatchlistEntry
from jobagent.fetchers.workday import fetch_workday, parse_board, posted_from_text
from jobagent.http import FetchError
from jobagent.watch import (
    add_to_config,
    board_from_url,
    find_boards,
    run_watch,
    slugs,
    to_markdown,
)

from .conftest import FakeHttp, load

TODAY = date(2026, 12, 21)
BOARD = "fabrikam.wd5.myworkdayjobs.com/Careers"


class FakePost:
    def __init__(self, routes: dict[str, str]):
        self.routes = routes
        self.calls: list[tuple[str, dict]] = []

    def __call__(self, url: str, body: dict[str, Any]) -> Any:
        self.calls.append((url, body))
        for fragment, fixture in self.routes.items():
            if fragment in url:
                return load(fixture)
        raise FetchError(f"{url}: HTTP Error 404: Not Found")


@pytest.fixture
def workday() -> tuple[FakeHttp, FakePost]:
    return (
        FakeHttp({"Software-Engineer--New-Grad_JR1001": "workday_job.json"}),
        FakePost({"/wday/cxs/fabrikam/Careers/jobs": "workday_jobs.json"}),
    )


def test_parse_board_and_posted_text():
    assert parse_board(BOARD) == ("fabrikam.wd5.myworkdayjobs.com", "fabrikam", "Careers")
    assert parse_board("https://x.wd1.myworkdayjobs.com/en-US/Ext")[2] == "Ext"
    assert parse_board("x.wd1.myworkdayjobs.com/othertenant/Ext")[1] == "othertenant"
    with pytest.raises(FetchError):
        parse_board("example.com/careers")
    when, kind = posted_from_text("Posted 3 Days Ago", TODAY)
    assert when.date() == date(2026, 12, 18) and kind == "posted"
    assert posted_from_text("Posted 30+ Days Ago", TODAY)[1] == "unknown"
    assert posted_from_text("", TODAY) == (None, "unknown")


def test_fetch_workday_reads_details_only_for_wanted_titles(workday):
    get, post = workday
    jobs = fetch_workday(
        "Fabrikam", BOARD, fetch=get, post=post, want=lambda t: "New Grad" in t, today=TODAY
    )
    assert [j.title for j in jobs] == [
        "Software Engineer, New Grad",
        "Senior Staff Software Engineer",
        "Account Executive",
    ]
    grad = jobs[0]
    assert grad.locations == ["California - San Diego", "Remote - US"]
    assert "Python" in grad.description and grad.remote
    assert grad.posted_at.date() == date(2026, 12, 19)  # startDate beats "2 days ago"
    assert grad.url.startswith("https://fabrikam.wd5.myworkdayjobs.com/Careers/job/")
    assert len(get.calls) == 1  # one detail page, not three
    assert jobs[1].url == (
        "https://fabrikam.wd5.myworkdayjobs.com/Careers"
        "/job/Washington---Seattle/Senior-Staff-Software-Engineer_JR1002"
    )


def test_board_from_url_covers_each_ats_and_explains_the_rest():
    cases = {
        "https://boards.greenhouse.io/northwind/jobs/123": ("greenhouse", "northwind"),
        "https://job-boards.greenhouse.io/northwind/jobs/123": ("greenhouse", "northwind"),
        "https://jobs.lever.co/litware/abc-123": ("lever", "litware"),
        "https://jobs.ashbyhq.com/tailspin/xyz": ("ashby", "tailspin"),
        "https://fabrikam.wd5.myworkdayjobs.com/en-US/Careers/job/X_JR1": ("workday", BOARD),
    }
    for url, expected in cases.items():
        board = board_from_url(url)
        assert (board.ats, board.token) == expected, url
    assert "iCIMS" in board_from_url("https://careers-acme.icims.com/jobs/1")
    assert "paste that job's link" in board_from_url("https://acme.com/careers")


def test_slugs():
    assert slugs("Scale AI, Inc.") == ["scaleai", "scale-ai", "scale"]
    assert slugs("Stripe") == ["stripe"]


def test_find_boards_by_name_and_by_link(fake_http, workday):
    found = find_boards("Litware", fetch=fake_http)
    assert [(b.ats, b.token, b.open_roles) for b in found.boards] == [("lever", "litware", 1)]
    assert "example.com/lever/lv1" in found.boards[0].sample
    missing = find_boards("Nobody Here", fetch=fake_http)
    assert not missing.boards and "Workday" in missing.message
    get, post = workday
    by_link = find_boards(f"https://{BOARD}/job/X_JR1001", fetch=get, post=post)
    assert by_link.boards[0].ats == "workday" and by_link.boards[0].open_roles == 3


def test_add_to_config_appends_once(tmp_path: Path):
    toml = tmp_path / "jobagent.toml"
    toml.write_text('[candidate]\ntype = "new-grad"\n')
    entry = WatchlistEntry("Fabrikam", "workday", BOARD)
    assert add_to_config(entry, toml) is True
    assert add_to_config(entry, toml) is False
    from jobagent.config import load_config

    assert load_config(toml).watchlist == [entry]


def test_run_watch_reports_new_fits_once(cfg: Config, workday):
    get, post = workday
    cfg.watchlist = [
        WatchlistEntry("Fabrikam", "workday", BOARD),
        WatchlistEntry("Moved Co", "lever", "movedco"),
    ]
    first = run_watch(cfg, None, [], TODAY, fetch=get, post=post)
    assert first.first_run
    assert [j.title for j in first.fits] == ["Software Engineer, New Grad"]
    assert len(first.other_new) == 2  # senior and sales roles
    assert first.errors and "Moved Co" in first.errors[0]
    cfg.watch.manual = ["Acme | https://acme.example/jobs"]
    md = to_markdown(first, TODAY)
    assert "New roles that fit you (1)" in md and "Couldn't read these boards" in md

    assert "Acme | https://acme.example/jobs" in to_markdown(
        run_watch(cfg, {}, [], TODAY, fetch=get, post=post), TODAY
    )
    seen = {}
    run_watch(cfg, seen, [], TODAY, fetch=get, post=post)
    again = run_watch(cfg, seen, [], TODAY, fetch=get, post=post)
    assert again.fits == [] and again.other_new == []
    assert "Nothing new that fits you." in to_markdown(again, TODAY)


def test_run_watch_skips_roles_already_applied(cfg: Config, workday):
    get, post = workday
    cfg.watchlist = [WatchlistEntry("Fabrikam", "workday", BOARD)]
    rows = [{"Company": "Fabrikam", "Role": "Software Engineer, New Grad", "Job Link": ""}]
    result = run_watch(cfg, {}, rows, TODAY, fetch=get, post=post)
    assert result.fits == []


def test_seen_key_keeps_job_ids_in_the_query():
    from jobagent.models import Job
    from jobagent.watch import seen_key

    a = Job("greenhouse:s", "Stripe", "SWE", "https://stripe.com/jobs/search?gh_jid=1")
    b = Job("greenhouse:s", "Stripe", "PM", "https://stripe.com/jobs/search?gh_jid=2")
    assert seen_key(a) != seen_key(b)
