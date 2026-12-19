"""Weekly summary from the tracker: what was sent, what came back, which sources work."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta

from jobagent.config import TrackerConfig
from jobagent.tracker import find_follow_ups

# Any of these means the company answered (a rejection is still a reply).
REPLIED = {"OA", "Recruiter Screen", "Interviewing", "Offer", "Rejected"}
POSITIVE = {"OA", "Recruiter Screen", "Interviewing", "Offer"}


@dataclass
class SourceStats:
    source: str
    applied: int = 0
    replied: int = 0
    positive: int = 0

    @property
    def reply_rate(self) -> float:
        return self.replied / self.applied if self.applied else 0.0


@dataclass
class WeeklySummary:
    week_start: date
    week_end: date
    sent_this_week: int = 0
    sent_last_week: int = 0
    sent_by_type: dict[str, int] = field(default_factory=dict)
    sent_by_source: dict[str, int] = field(default_factory=dict)
    total_applied: int = 0
    status_counts: dict[str, int] = field(default_factory=dict)
    sources: list[SourceStats] = field(default_factory=list)
    follow_ups_due: int = 0

    @property
    def replies(self) -> int:
        return sum(n for s, n in self.status_counts.items() if s in REPLIED)

    def to_dict(self) -> dict[str, object]:
        return {
            "week_start": self.week_start.isoformat(),
            "week_end": self.week_end.isoformat(),
            "sent_this_week": self.sent_this_week,
            "sent_last_week": self.sent_last_week,
            "sent_by_type": self.sent_by_type,
            "sent_by_source": self.sent_by_source,
            "total_applied": self.total_applied,
            "replies": self.replies,
            "status_counts": self.status_counts,
            "sources": [{**s.__dict__, "reply_rate": round(s.reply_rate, 3)} for s in self.sources],
            "follow_ups_due": self.follow_ups_due,
        }


def _date(value: str) -> date | None:
    try:
        return date.fromisoformat(value[:10]) if value else None
    except ValueError:
        return None


def weekly_summary(
    rows: list[dict[str, str]], week_end: date, cfg: TrackerConfig | None = None
) -> WeeklySummary:
    """Summarize the 7 days ending on ``week_end`` (inclusive), plus all-time pipeline stats."""
    cfg = cfg or TrackerConfig()
    start = week_end - timedelta(days=6)
    prev_start = start - timedelta(days=7)
    summary = WeeklySummary(week_start=start, week_end=week_end)
    by_type: Counter[str] = Counter()
    by_source_week: Counter[str] = Counter()
    statuses: Counter[str] = Counter()
    sources: dict[str, SourceStats] = {}

    for row in rows:
        applied = _date(row.get("Date Applied", ""))
        if applied is None or applied > week_end:
            continue
        status = row.get("Status", "") or "Applied"
        source = row.get("Source", "") or "unknown"
        summary.total_applied += 1
        statuses[status] += 1
        stats = sources.setdefault(source, SourceStats(source))
        stats.applied += 1
        stats.replied += status in REPLIED
        stats.positive += status in POSITIVE
        if start <= applied <= week_end:
            summary.sent_this_week += 1
            by_type[row.get("Type", "") or "unknown"] += 1
            by_source_week[source] += 1
        elif prev_start <= applied < start:
            summary.sent_last_week += 1

    summary.sent_by_type = dict(by_type.most_common())
    summary.sent_by_source = dict(by_source_week.most_common())
    summary.status_counts = dict(statuses.most_common())
    summary.sources = sorted(sources.values(), key=lambda s: (-s.positive, -s.reply_rate, s.source))
    summary.follow_ups_due = len(find_follow_ups(rows, week_end, cfg))
    return summary


def to_markdown(s: WeeklySummary, min_sample: int = 3) -> str:
    change = s.sent_this_week - s.sent_last_week
    lines = [
        f"# Weekly summary: {s.week_start:%b %d} to {s.week_end:%b %d}",
        "",
        f"- Sent this week: **{s.sent_this_week}** ({change:+d} vs last week's {s.sent_last_week})",
    ]
    if s.sent_by_type:
        lines.append("- By type: " + ", ".join(f"{k} {v}" for k, v in s.sent_by_type.items()))
    if s.sent_by_source:
        lines.append("- By source: " + ", ".join(f"{k} {v}" for k, v in s.sent_by_source.items()))
    lines.append(
        f"- All time: {s.total_applied} applied, {s.replies} replies "
        f"({', '.join(f'{k} {v}' for k, v in s.status_counts.items())})"
    )
    lines.append(f"- Follow-ups due: {s.follow_ups_due}")
    lines += ["", "## Sources", "", "| Source | Applied | Replies | Positive | Reply rate |",
              "|---|---|---|---|---|"]  # fmt: skip
    for src in s.sources:
        rate = f"{src.reply_rate:.0%}" if src.applied >= min_sample else "too few to tell"
        lines.append(f"| {src.source} | {src.applied} | {src.replied} | {src.positive} | {rate} |")
    weak = [x.source for x in s.sources if x.applied >= 10 and x.replied == 0]
    if weak:
        lines += ["", f"No replies yet from {', '.join(weak)} after 10+ applications each."]
    return "\n".join(lines) + "\n"
