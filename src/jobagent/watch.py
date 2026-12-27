"""Company watch: name a company, and each run reports only its new roles that fit you.

`find_boards` turns a company name or careers link into a readable job board
(Greenhouse, Lever, Ashby or Workday). `run_watch` checks the watched boards, remembers every
posting it has seen, and returns the new ones that pass your role filter and eligibility checks.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from jobagent import eligibility, filters
from jobagent.config import Config, WatchlistEntry
from jobagent.fetchers.boards import fetch_board
from jobagent.fetchers.workday import parse_board
from jobagent.http import FetchError, GetJson, PostJson, get_json, post_json
from jobagent.models import Job
from jobagent.scoring import score_job
from jobagent.tracker import applied_index

# Careers-page addresses we can read, and the token each one gives.
URL_PATTERNS = [
    ("greenhouse", re.compile(r"(?:job-)?boards(?:-api)?\.greenhouse\.io/(?:v1/boards/)?([\w-]+)")),
    ("greenhouse", re.compile(r"greenhouse\.io/embed/job_board\?for=([\w-]+)")),
    ("lever", re.compile(r"jobs\.(?:eu\.)?lever\.co/([\w.-]+)")),
    ("ashby", re.compile(r"jobs\.ashbyhq\.com/([\w.%-]+)")),
    (
        "workday",
        re.compile(r"([a-z0-9-]+\.wd\d+\.myworkdayjobs\.com/(?:[a-z]{2}-[A-Z]{2}/)?[\w-]+)"),
    ),
]
# Boards we can name but not read; the skill checks these with a browser or web fetch instead.
UNSUPPORTED = {
    "icims.com": "iCIMS",
    "smartrecruiters.com": "SmartRecruiters",
    "successfactors": "SAP SuccessFactors",
    "oraclecloud.com": "Oracle Cloud",
    "taleo.net": "Taleo",
    "jobvite.com": "Jobvite",
    "workable.com": "Workable",
    "bamboohr.com": "BambooHR",
    "rippling.com": "Rippling",
    "applytojob.com": "JazzHR",
}


@dataclass
class Board:
    ats: str
    token: str
    open_roles: int = 0
    sample: str = ""  # one title and link, so the user can confirm it's the right company

    def entry(self, company: str) -> WatchlistEntry:
        return WatchlistEntry(company=company, ats=self.ats, token=self.token)


@dataclass
class Lookup:
    boards: list[Board] = field(default_factory=list)
    message: str = ""  # why nothing was found, or what to do next


def slugs(name: str) -> list[str]:
    """Likely board tokens for a company name: 'Scale AI' -> scaleai, scale-ai, scale."""
    words = re.findall(r"[a-z0-9]+", name.lower().replace("&", " and "))
    words = [w for w in words if w not in {"inc", "llc", "ltd", "corp", "co", "the"}]
    if not words:
        return []
    found = ["".join(words), "-".join(words)]
    if len(words) > 1:
        found.append(words[0])
    return list(dict.fromkeys(found))


def board_from_url(url: str) -> Board | str:
    """A Board for a readable careers link, or a message explaining why it can't be read."""
    for ats, pattern in URL_PATTERNS:
        match = pattern.search(url)
        if match:
            token = match.group(1)
            if ats == "workday":
                host, _tenant, site = parse_board(token)
                token = f"{host}/{site}"
            return Board(ats=ats, token=token)
    for marker, name in UNSUPPORTED.items():
        if marker in url.lower():
            return (
                f"That board runs on {name}, which jobagent can't read yet. Add it under "
                '[watch] as manual = ["Company | <careers link>"] and each run will remind you '
                "to check it (the company-watch skill can check it with a browser)."
            )
    return (
        "That link isn't a Greenhouse, Lever, Ashby or Workday board. Open the company's "
        "careers page, click into any job, and paste that job's link instead."
    )


def probe(board: Board, fetch: GetJson = get_json, post: PostJson = post_json) -> Board | None:
    """Read the board once. None if it doesn't exist."""
    try:
        jobs = fetch_board(board.entry("?"), fetch=fetch, post=post, want=lambda _t: False)
    except (FetchError, KeyError, TypeError, AttributeError, ValueError):
        return None
    board.open_roles = len(jobs)
    if jobs:
        board.sample = f"{jobs[0].title} ({jobs[0].url})"
    return board


def find_boards(query: str, fetch: GetJson = get_json, post: PostJson = post_json) -> Lookup:
    query = query.strip()
    if "/" in query:  # a link
        board = board_from_url(query if "://" in query else f"https://{query}")
        if isinstance(board, str):
            return Lookup(message=board)
        found = probe(board, fetch, post)
        if not found:
            return Lookup(message=f"Couldn't read the {board.ats} board {board.token!r}.")
        return Lookup(boards=[found])
    boards = []
    for token in slugs(query):
        for ats in ("greenhouse", "ashby", "lever"):
            if any(b.ats == ats for b in boards):
                continue
            found = probe(Board(ats=ats, token=token), fetch, post)
            if found:
                boards.append(found)
    if not boards:
        return Lookup(
            message=(
                f"No Greenhouse, Lever or Ashby board found for {query!r}. Big companies often "
                "use Workday or their own site: paste a link to one of their job postings."
            )
        )
    boards.sort(key=lambda b: -b.open_roles)  # an active board is likelier the right one
    return Lookup(boards=boards)


def add_to_config(entry: WatchlistEntry, path: str | Path) -> bool:
    """Append a [[watchlist]] block to jobagent.toml. False if it's already there."""
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    if re.search(rf'token\s*=\s*"{re.escape(entry.token)}"', text):
        return False
    block = (
        f'\n[[watchlist]]\ncompany = "{entry.company}"\n'
        f'ats = "{entry.ats}"\ntoken = "{entry.token}"\n'
    )
    path.write_text(text.rstrip("\n") + "\n" + block, encoding="utf-8")
    return True


# ---------------------------------------------------------------- running the watch


@dataclass
class WatchResult:
    checked: list[str] = field(default_factory=list)
    fits: list[Job] = field(default_factory=list)
    other_new: list[Job] = field(default_factory=list)  # new, but not a fit (title, level...)
    errors: list[str] = field(default_factory=list)
    manual: list[str] = field(default_factory=list)  # boards to check by hand
    first_run: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "checked": self.checked,
            "first_run": self.first_run,
            "errors": self.errors,
            "manual": self.manual,
            "fits": [j.to_dict(include_description=True) for j in self.fits],
            "other_new": [{"company": j.company, "title": j.title} for j in self.other_new],
        }


def seen_key(job: Job) -> str:
    # Keep the query string: some boards (Stripe's, for one) put the job id there.
    url = re.sub(r"^https?://(www\.)?", "", job.url.strip().split("#", 1)[0]).rstrip("/")
    return f"{filters.normalize_company(job.company)}|{url}"


def load_seen(path: str | Path) -> dict[str, str] | None:
    path = Path(path)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def save_seen(seen: dict[str, str], path: str | Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(seen, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def run_watch(
    cfg: Config,
    seen: dict[str, str] | None,
    tracker_rows: list[dict[str, str]],
    today: date,
    entries: list[WatchlistEntry] | None = None,
    fetch: GetJson = get_json,
    post: PostJson = post_json,
) -> WatchResult:
    """Check the boards; new postings are added to `seen` (the caller saves it)."""
    result = WatchResult(first_run=seen is None, manual=list(cfg.watch.manual))
    seen = {} if seen is None else seen
    entries = cfg.watchlist if entries is None else entries
    new: list[Job] = []
    for entry in entries:
        try:
            jobs = fetch_board(
                entry,
                fetch=fetch,
                post=post,
                want=lambda title: filters.title_matches(title, cfg.search),
            )
        except (FetchError, KeyError, TypeError, AttributeError, ValueError) as exc:
            result.errors.append(f"{entry.company} ({entry.ats}): {exc}")
            continue
        result.checked.append(f"{entry.company} ({entry.ats}, {len(jobs)} open)")
        for job in jobs:
            key = seen_key(job)
            if key not in seen:
                seen[key] = today.isoformat()
                new.append(job)

    roles = [
        j
        for j in new
        if filters.matches_role(j, cfg.search) and eligibility.term_matches(j, cfg.candidate.terms)
    ]
    role_ids = {id(j) for j in roles}
    result.other_new = [j for j in new if id(j) not in role_ids]
    for job in filters.dedupe(roles, applied_index(tracker_rows)):
        if job.already_applied and cfg.search.skip_already_applied:
            continue
        filters.apply_screen(job, cfg.screen)
        filters.location_tier(job, cfg.locations)
        blocker = eligibility.check(job, cfg.candidate, today)
        if blocker and not job.screen.startswith("excluded"):
            job.screen = f"excluded: {blocker}"
        score_job(job, cfg.profile, cfg.candidate, today)
        (result.other_new if job.screen.startswith("excluded") else result.fits).append(job)
    result.fits.sort(key=lambda j: (-j.score, j.company.lower()))
    return result


def to_markdown(result: WatchResult, today: date, limit: int = 15) -> str:
    lines = [f"# Company watch, {today:%a %b %d}", ""]
    if result.checked:
        lines += [f"Checked: {', '.join(result.checked)}.", ""]
    if result.first_run:
        lines += [
            "First run: everything open now counts as new. Later runs show only new roles.",
            "",
        ]
    if result.fits:
        lines.append(f"## New roles that fit you ({len(result.fits)})")
        lines.append("")
        for i, job in enumerate(result.fits[:limit], 1):
            where = ", ".join(job.locations) or "location not stated"
            lines.append(f"{i}. **{job.company}**: {job.title} ({where}) [score {job.score}]")
            when = f"{job.date_kind} {job.posted_at:%b %d}" if job.posted_at else "date unknown"
            lines.append(f"   - {when}: {job.url}")
            if job.flags:
                lines.append(f"   - Flags: {'; '.join(job.flags)}")
            lines.append(f"   - Why: {'; '.join(job.reasons)}")
        if len(result.fits) > limit:
            lines.append(f"   ...and {len(result.fits) - limit} more (use --format json).")
    else:
        lines.append("Nothing new that fits you.")
    if result.other_new:
        lines += ["", f"Also new but not a fit for your settings: {len(result.other_new)}."]
    if result.errors:
        lines += ["", "## Couldn't read these boards", ""]
        lines += [f"- {e}" for e in result.errors]
        lines.append("  Check them yourself this time, or re-add them with a fresh job link.")
    if result.manual:
        lines += ["", "## Check by hand (jobagent can't read these boards)", ""]
        lines += [f"- {m}" for m in result.manual]
    return "\n".join(lines) + "\n"
