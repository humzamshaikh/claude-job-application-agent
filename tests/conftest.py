from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from jobagent.config import Config, config_from_dict

FIXTURES = Path(__file__).parent / "fixtures"

# Monday 7:30am Pacific, so the window reaches back to Friday's run.
NOW = datetime(2026, 12, 21, 15, 30, tzinfo=UTC)


def load(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text())


class FakeHttp:
    """Maps URL substrings to fixture files; raises like the real client on unknown URLs."""

    def __init__(self, routes: dict[str, str]):
        self.routes = routes
        self.calls: list[str] = []

    def __call__(self, url: str) -> Any:
        from jobagent.http import FetchError

        self.calls.append(url)
        for fragment, fixture in self.routes.items():
            if fragment in url:
                return load(fixture)
        raise FetchError(f"{url}: HTTP Error 404: Not Found")


@pytest.fixture
def fake_http() -> FakeHttp:
    return FakeHttp(
        {
            "SimplifyJobs": "simplify_listings.json",
            "boards-api.greenhouse.io/v1/boards/northwind": "greenhouse_jobs.json",
            "api.lever.co/v0/postings/litware": "lever_postings.json",
            "api.ashbyhq.com/posting-api/job-board/tailspin": "ashby_board.json",
            "search_by_date": "hn_search.json",
            "items/999": "hn_thread.json",
        }
    )


@pytest.fixture
def cfg(tmp_path: Path) -> Config:
    tracker = tmp_path / "applications.csv"
    tracker.write_text((FIXTURES / "applications.csv").read_text())
    return config_from_dict(
        {
            "search": {"max_years_experience": 1},
            "watchlist": [
                {"company": "Northwind Payments", "ats": "greenhouse", "token": "northwind"},
                {"company": "Litware", "ats": "lever", "token": "litware"},
                {"company": "Tailspin Labs", "ats": "ashby", "token": "tailspin"},
                {"company": "Moved Co", "ats": "lever", "token": "movedco"},
            ],
            "locations": {
                "tier1": ["Remote", "San Diego", "California", "CA"],
                "tier2": ["New York", "NY", "TX"],
            },
            "profile": {
                "graduation_years": [2027],
                "skills": ["python", "react", "typescript", "aws"],
            },
            "screen": {
                "exclude": {"gambling": ["dice", "casino"]},
                "gray": {"ad-tech": ["adtech"]},
            },
            "tracker": {"path": str(tracker)},
        }
    )
