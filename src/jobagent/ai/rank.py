"""Re-rank the top digest roles with an AI model, keeping the rule-based score as a tiebreaker."""

from __future__ import annotations

import json
import re
from typing import Any

from jobagent.ai.prompts import RANK_PROMPT, RANK_SYSTEM
from jobagent.ai.providers import AIError, Provider
from jobagent.config import CandidateConfig
from jobagent.models import Job

DESCRIPTION_CHARS = 1500


def parse_json_list(text: str) -> list[dict[str, Any]]:
    """Read a JSON list from a model reply, tolerating code fences or a sentence around it."""
    match = re.search(r"\[.*\]", text, re.S)
    if not match:
        raise AIError("The AI reply had no JSON list in it.")
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError as exc:
        raise AIError(f"The AI reply wasn't valid JSON: {exc}") from exc
    if not isinstance(data, list):
        raise AIError("The AI reply wasn't a JSON list.")
    return [item for item in data if isinstance(item, dict)]


def describe(job: Job, n: int) -> str:
    where = ", ".join(job.locations) or "location not stated"
    flags = f"\nNotes: {'; '.join(job.flags)}" if job.flags else ""
    text = (job.description or "").strip()[:DESCRIPTION_CHARS] or "(no description in the feed)"
    return f"[{n}] {job.company}: {job.title} ({where}){flags}\n{text}"


def candidate_line(c: CandidateConfig) -> str:
    parts = [c.type, ", ".join(c.role_families), c.degree or "", f"graduating {c.graduation}"]
    if c.needs_sponsorship:
        parts.append("needs visa sponsorship")
    return "; ".join(p for p in parts if p and p != "graduating ")


def ai_rank(
    jobs: list[Job],
    background: str,
    candidate: CandidateConfig,
    provider: Provider,
    top: int = 15,
) -> list[Job]:
    """Score the first `top` jobs with the model and move the best fits up. Returns a new list."""
    head, tail = jobs[:top], jobs[top:]
    if not head:
        return list(jobs)
    prompt = RANK_PROMPT.format(
        background=background.strip() or "(none given; judge from the setup line)",
        candidate=candidate_line(candidate),
        postings="\n\n".join(describe(job, n) for n, job in enumerate(head, 1)),
    )
    for item in parse_json_list(provider.complete(RANK_SYSTEM, prompt)):
        try:
            job = head[int(item["n"]) - 1]
            job.ai_fit = max(0, min(100, int(item["fit"])))
        except (KeyError, ValueError, TypeError, IndexError):
            continue
        job.ai_why = str(item.get("why", "")).strip()
        job.ai_gap = str(item.get("gap", "")).strip()
    # Jobs the model skipped keep their place after the ones it scored.
    head.sort(key=lambda j: (j.ai_fit is None, -(j.ai_fit or 0), -j.score))
    return head + tail
