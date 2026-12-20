"""Shared data types."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from typing import Any, Literal

DateKind = Literal["posted", "updated", "unknown"]


@dataclass
class Job:
    """One job posting, normalized across sources."""

    source: str
    company: str
    title: str
    url: str
    locations: list[str] = field(default_factory=list)
    posted_at: datetime | None = None
    date_kind: DateKind = "posted"
    remote: bool = False
    description: str = ""
    category: str = ""
    degrees: list[str] = field(default_factory=list)  # e.g. ["Bachelor's", "Master's"]
    terms: list[str] = field(default_factory=list)  # internships, e.g. ["Summer 2027"]
    sponsorship: str = ""  # as the source states it, if it does
    # Filled in by later pipeline stages.
    screen: str = ""  # "", "excluded: <reason>" or "gray: <reason>"
    location_tier: int | None = None  # 1, 2, 3 (anywhere else in country), 4 (outside country)
    score: int = 0
    reasons: list[str] = field(default_factory=list)
    already_applied: bool = False
    duplicate_reason: str = ""
    also_seen_on: list[str] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)  # eligibility notes, e.g. "no sponsorship"
    deadline: date | None = None
    ai_fit: int | None = None  # 0-100 from `digest --ai`, if run
    ai_why: str = ""
    ai_gap: str = ""

    def to_dict(self, include_description: bool = False) -> dict[str, Any]:
        data = asdict(self)
        data["posted_at"] = self.posted_at.isoformat() if self.posted_at else None
        data["deadline"] = self.deadline.isoformat() if self.deadline else None
        if not include_description:
            data.pop("description")
        return data
