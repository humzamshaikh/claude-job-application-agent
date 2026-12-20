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
                degrees=list(item.get("degrees") or []),
                terms=[t for t in item.get("terms") or [] if t and t != "N/A"],
                sponsorship=""
                if item.get("sponsorship") in (None, "Other")
                else item["sponsorship"],
            )
        )
    return jobs


def fetch_simplify(
    categories: list[str],
    url: str | list[str],
    local_file: str | Path | list[str | Path] | None = None,
    fetch: GetJson = get_json,
) -> list[Job]:
    """Read listings from local clones (preferred, faster) or from the raw URLs."""
    if local_file:
        files = local_file if isinstance(local_file, list) else [local_file]
        listings = [x for f in files for x in json.loads(Path(f).read_text(encoding="utf-8"))]
    else:
        urls = url if isinstance(url, list) else [url]
        listings = [x for u in urls for x in fetch(u)]
    return parse_simplify(listings, categories)
