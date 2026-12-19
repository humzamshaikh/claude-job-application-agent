"""Hacker News "Ask HN: Who is hiring?" via the Algolia API."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from jobagent.fetchers._util import from_epoch, looks_remote, strip_html
from jobagent.http import GetJson, get_json
from jobagent.models import Job

SEARCH_URL = (
    "https://hn.algolia.com/api/v1/search_by_date"
    "?tags=story,author_whoishiring&query=who%20is%20hiring"
)
ITEM_URL = "https://hn.algolia.com/api/v1/items/{id}"


def find_thread_id(search: dict[str, Any]) -> int | None:
    for hit in search.get("hits", []):
        if "who is hiring" in (hit.get("title") or "").lower():
            return int(hit["objectID"])
    return None


def parse_comment(comment: dict[str, Any]) -> Job | None:
    """HN posts conventionally start 'Company | Role | Location | ...'."""
    raw = comment.get("text") or ""
    text = strip_html(raw)
    if not text:
        return None
    first_line = strip_html(raw.split("<p>", 1)[0])[:300]
    parts = [p.strip() for p in first_line.split("|")]
    company = parts[0] if parts else "Unknown"
    title = parts[1] if len(parts) > 1 else ""
    locations = [p for p in parts[2:4] if p]
    return Job(
        source="hn",
        company=company[:80],
        title=title[:120],
        url=f"https://news.ycombinator.com/item?id={comment.get('id')}",
        locations=locations,
        posted_at=from_epoch(comment.get("created_at_i")),
        remote=looks_remote(first_line),
        description=text,
    )


def fetch_hn_who_is_hiring(
    keywords: list[str], since: datetime | None = None, fetch: GetJson = get_json
) -> list[Job]:
    """Top-level comments in the latest thread that mention one of the keywords."""
    thread_id = find_thread_id(fetch(SEARCH_URL))
    if thread_id is None:
        return []
    thread = fetch(ITEM_URL.format(id=thread_id))
    wanted = [k.lower() for k in keywords]
    jobs = []
    for comment in thread.get("children", []):
        job = parse_comment(comment)
        if job is None:
            continue
        if since and job.posted_at and job.posted_at < since:
            continue
        if wanted and not any(k in job.description.lower() for k in wanted):
            continue
        jobs.append(job)
    return jobs
