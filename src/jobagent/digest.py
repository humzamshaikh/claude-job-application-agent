"""The digest pipeline: fetch -> window -> role filter -> dedupe -> screen -> tier -> score."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

from jobagent import eligibility, filters
from jobagent.config import Config
from jobagent.fetchers import fetch_hn_who_is_hiring, fetch_simplify, fetch_watchlist
from jobagent.http import FetchError, GetJson, PostJson, get_json, post_json
from jobagent.models import Job
from jobagent.scoring import score_job
from jobagent.tracker import applied_index, open_tracker


@dataclass
class DigestResult:
    since: datetime
    jobs: list[Job] = field(default_factory=list)
    excluded: list[Job] = field(default_factory=list)
    already_applied: list[Job] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "since": self.since.isoformat(),
            "counts": self.counts,
            "errors": self.errors,
            "jobs": [j.to_dict() for j in self.jobs],
            "excluded": [j.to_dict() for j in self.excluded],
            "already_applied": [j.to_dict() for j in self.already_applied],
        }


def collect(
    cfg: Config,
    since: datetime,
    simplify_file: str | Path | None = None,
    fetch: GetJson = get_json,
    post: PostJson = post_json,
) -> tuple[list[Job], list[str]]:
    jobs: list[Job] = []
    errors: list[str] = []
    if cfg.sources.simplify_new_grad:
        try:
            jobs += fetch_simplify(
                cfg.search.simplify_categories,
                cfg.sources.simplify_urls or cfg.sources.simplify_listings_url,
                local_file=simplify_file,
                fetch=fetch,
            )
        except (FetchError, OSError, ValueError) as exc:
            errors.append(f"SimplifyJobs: {exc}")
    if cfg.watchlist:
        board_jobs, board_errors = fetch_watchlist(
            cfg.watchlist,
            fetch=fetch,
            post=post,
            want=lambda title: filters.title_matches(title, cfg.search),
        )
        jobs += board_jobs
        errors += board_errors
    if cfg.sources.hn_who_is_hiring:
        try:
            jobs += fetch_hn_who_is_hiring(cfg.search.hn_keywords, since=since, fetch=fetch)
        except (FetchError, KeyError, ValueError) as exc:
            errors.append(f"Hacker News: {exc}")
    return jobs, errors


def process(
    jobs: list[Job],
    cfg: Config,
    since: datetime,
    tracker_rows: list[dict[str, str]],
    today: date | None = None,
) -> DigestResult:
    """Pure function over already-fetched jobs (easy to test)."""
    today = today or since.date()
    result = DigestResult(since=since)
    result.counts["fetched"] = len(jobs)

    recent = [j for j in jobs if filters.in_window(j, since)]
    result.counts["in_window"] = len(recent)

    # HN posts are free text, so their keyword match already happened in the fetcher.
    roles = [
        j
        for j in recent
        if (j.source == "hn" or filters.matches_role(j, cfg.search))
        and eligibility.term_matches(j, cfg.candidate.terms)
    ]
    result.counts["role_match"] = len(roles)

    unique = filters.dedupe(roles, applied_index(tracker_rows))
    result.counts["unique"] = len(unique)

    if cfg.search.skip_already_applied:  # duplicate guard
        result.already_applied = [j for j in unique if j.already_applied]
        unique = [j for j in unique if not j.already_applied]
    result.counts["skipped_already_applied"] = len(result.already_applied)

    for job in unique:
        filters.apply_screen(job, cfg.screen)
        filters.location_tier(job, cfg.locations)
        blocker = eligibility.check(job, cfg.candidate, today)
        if blocker and not job.screen.startswith("excluded"):
            job.screen = f"excluded: {blocker}"
        score_job(job, cfg.profile, cfg.candidate, today)
        (result.excluded if job.screen.startswith("excluded") else result.jobs).append(job)

    result.jobs.sort(key=lambda j: (-j.score, j.company.lower()))
    result.counts["excluded_by_screen"] = len(result.excluded)
    result.counts["kept"] = len(result.jobs)
    return result


def run_digest(
    cfg: Config,
    now: datetime,
    since: datetime | None = None,
    simplify_file: str | Path | None = None,
    fetch: GetJson = get_json,
) -> DigestResult:
    since = since or filters.since_last_run(now, cfg.timing.timezone, cfg.timing.run_hour)
    jobs, errors = collect(cfg, since, simplify_file=simplify_file, fetch=fetch)
    result = process(jobs, cfg, since, open_tracker(cfg.tracker).rows(), today=now.date())
    result.errors = errors
    return result


def to_markdown(result: DigestResult, limit: int = 25) -> str:
    c = result.counts
    lines = [
        f"# Candidate roles since {result.since:%a %b %d %H:%M %Z}".rstrip(),
        "",
        f"Fetched {c.get('fetched', 0)}, in window {c.get('in_window', 0)}, "
        f"role match {c.get('role_match', 0)}, unique {c.get('unique', 0)}, "
        f"excluded by screen {c.get('excluded_by_screen', 0)}, "
        f"already applied {c.get('skipped_already_applied', 0)}.",
        "",
    ]
    for i, job in enumerate(result.jobs[:limit], 1):
        where = ", ".join(job.locations) or "location not stated"
        when = f"{job.date_kind} {job.posted_at:%b %d}" if job.posted_at else "date unknown"
        lines.append(f"{i}. **{job.company}**: {job.title} ({where}) [score {job.score}]")
        seen = f" (also on {', '.join(job.also_seen_on)})" if job.also_seen_on else ""
        lines.append(f"   - {job.source}{seen}, {when}: {job.url}")
        if job.screen:
            lines.append(f"   - Screen: {job.screen}")
        if job.already_applied:
            lines.append("   - Already in tracker (possible repost)")
        if job.flags:
            lines.append(f"   - Flags: {'; '.join(job.flags)}")
        lines.append(f"   - Why: {'; '.join(job.reasons)}")
        if job.ai_fit is not None:
            gap = f" Gap: {job.ai_gap}" if job.ai_gap else ""
            lines.append(f"   - AI fit {job.ai_fit}/100: {job.ai_why}{gap}")
    if result.already_applied:
        skipped = "; ".join(f"{j.company} ({j.duplicate_reason})" for j in result.already_applied)
        lines += ["", f"Already applied (skipped): {skipped}"]
    if result.excluded:
        lines += [
            "",
            "Excluded: " + "; ".join(f"{j.company} ({j.screen})" for j in result.excluded),
        ]
    if result.errors:
        lines += ["", "Sources not read: " + "; ".join(result.errors)]
    return "\n".join(lines) + "\n"
