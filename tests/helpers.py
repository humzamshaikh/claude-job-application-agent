"""Shared by the tests: a made-up person and a stand-in for the network."""

import json
from pathlib import Path

from shortlist import config, sources

from tests import PLUGIN

SCRIPT = PLUGIN / "scripts" / "jobs.py"
FIXTURES = Path(__file__).resolve().parent / "fixtures"

NOW = 1797811200 + 86400  # the day after the newest saved posting


def settings(**changes):
    data = {
        "version": 1,
        "candidate": {
            "graduation": "2027-05",
            "degree": "bachelor",
            "needs_sponsorship": False,
            "us_citizen": True,
            "has_clearance": False,
            "max_years_experience": 1,
        },
        "job_types": ["full-time", "internship", "part-time"],
        "roles": {
            "include": ["software engineer", "full stack", "backend", "frontend"],
            "exclude": ["hardware", "mechanical", "sales"],
        },
        "locations": {"remote_us": True, "states": ["TX", "NY", "CA"], "big_us_cities": True},
        "skills": {"have": ["python", "react"], "weak": ["kubernetes"]},
    }
    for path, value in changes.items():
        *groups, key = path.split("__")
        target = data
        for g in groups:
            target = target.setdefault(g, {})
        target[key] = value
    return data


def cfg(**changes):
    return config.parse(json.dumps(settings(**changes)))


def job(title="Software Engineer", text="", locations=("Austin, TX",), **extra):
    made = sources.job("Test", "Example Co", title, "https://example.com/1", locations, NOW, text)
    return dict(made, **extra)


def fixture(name):
    return (FIXTURES / name).read_text(encoding="utf-8")


def each(function, items):
    """net.each without threads."""
    for item in items:
        try:
            yield item, function(item), None
        except Exception as e:
            yield item, None, str(e) or type(e).__name__


class Web:
    """Answers from saved pages. Anything else fails, like a site that is down."""

    def __init__(self, pages):
        self.pages, self.asked = pages, []

    def __call__(self, url, data=None, tries=2):
        self.asked.append(url)
        for part, page in self.pages.items():
            if part in url:
                return page
        raise OSError("the site is down")
