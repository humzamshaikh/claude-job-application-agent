"""Company job boards: Greenhouse, Lever and Ashby public posting APIs."""

from __future__ import annotations

from collections.abc import Callable

from jobagent.config import WatchlistEntry
from jobagent.fetchers._util import from_epoch, from_iso, looks_remote, strip_html
from jobagent.http import FetchError, GetJson, get_json
from jobagent.models import Job

GREENHOUSE_URL = "https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true"
LEVER_URL = "https://api.lever.co/v0/postings/{token}?mode=json"
ASHBY_URL = "https://api.ashbyhq.com/posting-api/job-board/{token}"


def fetch_greenhouse(company: str, token: str, fetch: GetJson = get_json) -> list[Job]:
    data = fetch(GREENHOUSE_URL.format(token=token))
    jobs = []
    for item in data.get("jobs", []):
        location = (item.get("location") or {}).get("name", "")
        # first_published is the real post date; fall back to updated_at.
        published = item.get("first_published")
        jobs.append(
            Job(
                source=f"greenhouse:{token}",
                company=company,
                title=item.get("title", "").strip(),
                url=item.get("absolute_url", ""),
                locations=[location] if location else [],
                posted_at=from_iso(published or item.get("updated_at")),
                date_kind="posted" if published else "updated",
                remote=looks_remote(location),
                description=strip_html(item.get("content", "")),
            )
        )
    return jobs


def fetch_lever(company: str, token: str, fetch: GetJson = get_json) -> list[Job]:
    data = fetch(LEVER_URL.format(token=token))
    jobs = []
    for item in data:
        categories = item.get("categories") or {}
        locations = categories.get("allLocations") or (
            [categories["location"]] if categories.get("location") else []
        )
        created = item.get("createdAt")
        jobs.append(
            Job(
                source=f"lever:{token}",
                company=company,
                title=item.get("text", "").strip(),
                url=item.get("hostedUrl", ""),
                locations=list(locations),
                posted_at=from_epoch(created / 1000) if created else None,
                remote=item.get("workplaceType") == "remote" or looks_remote(*locations),
                description=item.get("descriptionPlain", ""),
                category=categories.get("commitment", ""),
            )
        )
    return jobs


def fetch_ashby(company: str, token: str, fetch: GetJson = get_json) -> list[Job]:
    data = fetch(ASHBY_URL.format(token=token))
    jobs = []
    for item in data.get("jobs", []):
        if item.get("isListed") is False:
            continue
        locations = [item.get("location", "")] + [
            loc.get("location", "") for loc in item.get("secondaryLocations") or []
        ]
        locations = [loc for loc in locations if loc]
        jobs.append(
            Job(
                source=f"ashby:{token}",
                company=company,
                title=item.get("title", "").strip(),
                url=item.get("jobUrl", ""),
                locations=locations,
                posted_at=from_iso(item.get("publishedAt")),
                remote=bool(item.get("isRemote")) or looks_remote(*locations),
                description=item.get("descriptionPlain", ""),
                category=item.get("employmentType", ""),
            )
        )
    return jobs


FETCHERS: dict[str, Callable[..., list[Job]]] = {
    "greenhouse": fetch_greenhouse,
    "lever": fetch_lever,
    "ashby": fetch_ashby,
}


def fetch_watchlist(
    entries: list[WatchlistEntry], fetch: GetJson = get_json
) -> tuple[list[Job], list[str]]:
    """Fetch every watchlist board. Returns (jobs, errors); one bad board never stops the run."""
    jobs: list[Job] = []
    errors: list[str] = []
    for entry in entries:
        try:
            jobs.extend(FETCHERS[entry.ats](entry.company, entry.token, fetch=fetch))
        except (FetchError, KeyError, TypeError, AttributeError) as exc:
            errors.append(f"{entry.company} ({entry.ats}:{entry.token}): {exc}")
    return jobs, errors
