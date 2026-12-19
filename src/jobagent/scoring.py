"""Transparent fit score: every point added or removed comes with a reason."""

from __future__ import annotations

import re

from jobagent.config import ProfileConfig
from jobagent.filters import _word_in, required_years
from jobagent.models import Job

# Technologies worth noticing in a posting. If one is mentioned and not in the profile's
# skills, the digest calls it out as a gap.
KNOWN_TECH = [
    "python", "java", "javascript", "typescript", "go", "golang", "rust", "c++", "c#", "ruby",
    "kotlin", "swift", "scala", "php", "sql", "react", "angular", "vue", "node.js", "django",
    "flask", "spring", "rails", "aws", "gcp", "azure", "kubernetes", "docker", "terraform",
    "postgres", "postgresql", "mysql", "mongodb", "redis", "kafka", "spark", "graphql",
    "dynamodb", "lambda", "pytorch", "tensorflow", "cuda", "linux",
]  # fmt: skip

CLEARANCE = re.compile(r"\b(ts/sci|top secret|security clearance|polygraph|\bpoly\b)", re.I)
GRAD_YEAR = re.compile(
    r"\bnew grad(?:uate)?s?\W{0,3}(20\d\d)\b|"
    r"\b(20\d\d)\s*(?:grad(?:uate|uates|uation)?s?|class)\b|"
    r"\bclass of (20\d\d)\b|\bgraduat\w* (?:in|by|between) [^.]{0,40}?(20\d\d)",
    re.I,
)

TIER_POINTS = {1: 20, 2: 10, 3: 0, 4: -30}
TIER_LABEL = {
    1: "first-choice location",
    2: "second-choice location",
    3: "other location",
    4: "outside the country",
}


def _mentions(term: str, text: str) -> bool:
    if term in {"c++", "c#", "node.js"}:
        return term in text
    return _word_in(term, text)


def score_job(job: Job, profile: ProfileConfig) -> int:
    """Score 0-100 and fill ``job.reasons``."""
    text = f"{job.title} {job.description}".lower()
    skills = {s.lower() for s in profile.skills}
    score = 50
    reasons: list[str] = []

    if job.location_tier is not None:
        pts = TIER_POINTS[job.location_tier]
        score += pts
        reasons.append(f"{pts:+d} {TIER_LABEL[job.location_tier]}")

    matched = sorted(s for s in skills if _mentions(s, text))
    if matched:
        pts = min(15, 3 * len(matched))
        score += pts
        reasons.append(f"+{pts} skills match: {', '.join(matched)}")

    gaps = sorted(t for t in KNOWN_TECH if t not in skills and _mentions(t, text))
    if gaps:
        pts = min(10, 2 * len(gaps))
        score -= pts
        reasons.append(f"-{pts} mentions skills you don't list: {', '.join(gaps)}")

    years = required_years(job.description)
    if years:
        reasons.append(f"+0 asks for {years}+ years")

    grad_years = {int(y) for m in GRAD_YEAR.finditer(text) for y in m.groups() if y}
    if grad_years and profile.graduation_years:
        if grad_years & set(profile.graduation_years):
            score += 10
            reasons.append(f"+10 graduation window includes {sorted(grad_years)}")
        else:
            score -= 25
            reasons.append(f"-25 graduation window {sorted(grad_years)} doesn't match yours")

    if CLEARANCE.search(text):
        score -= 20
        reasons.append("-20 requires a security clearance")

    if job.screen.startswith("gray"):
        reasons.append(f"+0 screen note ({job.screen[6:]})")

    if job.already_applied:
        score -= 40
        reasons.append("-40 already in your tracker (likely a repost)")

    job.score = max(0, min(100, score))
    job.reasons = reasons
    return job.score
