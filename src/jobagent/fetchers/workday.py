"""Workday job boards (company.wdN.myworkdayjobs.com), read through their public JSON API.

A board is named by its careers-site address, e.g.
``acme.wd5.myworkdayjobs.com/Careers``. The tenant is the first part
of the host; write ``host/tenant/site`` in the rare case where it differs.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta

from jobagent.fetchers._util import looks_remote, strip_html
from jobagent.http import FetchError, GetJson, PostJson, get_json, post_json
from jobagent.models import Job

PAGE = 20
_HOST = re.compile(r"^[a-z0-9-]+\.wd\d+\.myworkdayjobs\.com$", re.I)
_POSTED = re.compile(r"posted\s+(today|yesterday|(\d+)\+?\s+days?\s+ago)", re.I)


def parse_board(token: str) -> tuple[str, str, str]:
    """Split a board token into (host, tenant, site)."""
    parts = [p for p in token.replace("https://", "").split("/") if p and p.lower() != "en-us"]
    if len(parts) not in (2, 3) or not _HOST.match(parts[0]):
        raise FetchError(
            f"Workday board {token!r} should look like company.wd5.myworkdayjobs.com/SiteName"
        )
    host = parts[0].lower()
    tenant = parts[1] if len(parts) == 3 else host.split(".")[0]
    return host, tenant, parts[-1]


def posted_from_text(text: str, today: date) -> tuple[datetime | None, str]:
    """'Posted 3 Days Ago' -> a date. '30+ Days Ago' only bounds it, so it's marked unknown."""
    match = _POSTED.search(text or "")
    if not match:
        return None, "unknown"
    word = match.group(1).lower()
    days = 0 if word == "today" else 1 if word == "yesterday" else int(match.group(2))
    when = datetime.combine(today - timedelta(days=days), datetime.min.time(), tzinfo=UTC)
    return when, ("unknown" if "+" in match.group(0) else "posted")


def fetch_workday(
    company: str,
    token: str,
    fetch: GetJson = get_json,
    post: PostJson = post_json,
    want: Callable[[str], bool] | None = None,
    today: date | None = None,
    max_jobs: int = 400,
) -> list[Job]:
    """Every posting on the board. Full descriptions are read only for titles `want` accepts
    (one extra request each), so a big board stays quick."""
    host, tenant, site = parse_board(token)
    api = f"https://{host}/wday/cxs/{tenant}/{site}"
    today = today or datetime.now(UTC).date()
    jobs: list[Job] = []
    offset, total = 0, 1
    while offset < total and offset < max_jobs:
        page = post(f"{api}/jobs", {"appliedFacets": {}, "limit": PAGE, "offset": offset})
        if offset == 0:
            total = int(page.get("total") or 0)
        postings = page.get("jobPostings") or []
        if not postings:
            break
        offset += PAGE
        for item in postings:
            path = item.get("externalPath", "")
            title = (item.get("title") or "").strip()
            posted_at, kind = posted_from_text(item.get("postedOn", ""), today)
            location = item.get("locationsText", "")
            job = Job(
                source=f"workday:{tenant}",
                company=company,
                title=title,
                url=f"https://{host}/{site}{path}",
                locations=[location] if location else [],
                posted_at=posted_at,
                date_kind=kind,
                remote=looks_remote(location),
            )
            if want is None or want(title):
                _add_details(job, fetch(f"{api}{path}").get("jobPostingInfo") or {})
            jobs.append(job)
    return jobs


def _add_details(job: Job, info: dict) -> None:
    locations = [info.get("location", ""), *(info.get("additionalLocations") or [])]
    job.locations = [loc for loc in locations if loc] or job.locations
    job.description = strip_html(info.get("jobDescription", ""))
    job.url = info.get("externalUrl") or job.url
    job.category = info.get("timeType", "")
    job.remote = job.remote or looks_remote(info.get("remoteType", ""), *job.locations)
    if info.get("startDate"):  # Workday's posting date
        job.posted_at = datetime.fromisoformat(info["startDate"]).replace(tzinfo=UTC)
        job.date_kind = "posted"
