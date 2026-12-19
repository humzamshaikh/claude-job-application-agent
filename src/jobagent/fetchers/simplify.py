"""SimplifyJobs New-Grad list (structured listings.json)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from jobagent.fetchers._util import from_epoch, looks_remote
from jobagent.http import GetJson, get_json
from jobagent.models import Job


def parse_simplify(listings: list[dict[str, Any]], categories: list[str]) -> list[Job]:
    """Keep active, visible listings in the wanted categories."""
    wanted = {c.lower() for c in categories}
    jobs: list[Job] = []
    for item in listings:
        if not item.get("active") or not item.get("is_visible", True):
            continue
        category = item.get("category") or ""
        if wanted and category.lower() not in wanted:
            continue
        locations = list(item.get("locations") or [])
        jobs.append(
            Job(
                source="simplify",
                company=item.get("company_name", "").strip(),
                title=item.get("title", "").strip(),
                url=item.get("url", ""),
                locations=locations,
                posted_at=from_epoch(item.get("date_posted")),
                remote=looks_remote(*locations),
                category=category,
            )
        )
    return jobs


def fetch_simplify(
    categories: list[str],
    url: str,
    local_file: str | Path | None = None,
    fetch: GetJson = get_json,
) -> list[Job]:
    """Read listings from a local clone (preferred, faster) or from the raw URL."""
    if local_file:
        listings = json.loads(Path(local_file).read_text(encoding="utf-8"))
    else:
        listings = fetch(url)
    return parse_simplify(listings, categories)
