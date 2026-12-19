from __future__ import annotations

from datetime import date

from jobagent.cli import main
from jobagent.weekly import to_markdown, weekly_summary


def row(
    company: str, applied: str, status: str = "Applied", source: str = "", kind: str = "New Grad"
):
    return {"Company": company, "Role": "SWE", "Date Applied": applied, "Status": status,
            "Source": source, "Type": kind}  # fmt: skip


ROWS = [
    row("A", "2026-12-15", source="simplify"),
    row("B", "2026-12-16", "Rejected", "simplify"),
    row("C", "2026-12-17", "Recruiter Screen", "ashby", "Internship"),
    row("D", "2026-12-18", source="hn"),
    row("E", "2026-12-10", source="simplify"),  # last week
    row("F", "2026-11-01", "Interviewing", "ashby"),  # older
    row("G", "2026-12-25", source="simplify"),  # after week end, ignored
    row("H", "", source="simplify"),  # undated, ignored
]


def test_weekly_counts_and_sources():
    s = weekly_summary(ROWS, date(2026, 12, 19))
    assert (s.week_start, s.week_end) == (date(2026, 12, 13), date(2026, 12, 19))
    assert s.sent_this_week == 4 and s.sent_last_week == 1
    assert s.sent_by_type == {"New Grad": 3, "Internship": 1}
    assert s.sent_by_source == {"simplify": 2, "ashby": 1, "hn": 1}
    assert s.total_applied == 6 and s.replies == 3
    ashby = s.sources[0]  # most positive replies ranks first
    assert (ashby.source, ashby.applied, ashby.replied, ashby.positive) == ("ashby", 2, 2, 2)
    simplify = next(x for x in s.sources if x.source == "simplify")
    assert simplify.replied == 1 and simplify.positive == 0
    assert s.follow_ups_due == 0  # nothing 14+ days old and still Applied


def test_weekly_markdown():
    md = to_markdown(weekly_summary(ROWS, date(2026, 12, 19)))
    assert "Sent this week: **4** (+3 vs last week's 1)" in md
    assert "| hn | 1 | 0 | 0 | too few to tell |" in md
    assert "| simplify | 3 | 1 | 0 | 33% |" in md


def test_weak_source_callout():
    rows = [row(f"X{i}", "2026-12-01", source="wellfound") for i in range(10)]
    assert "No replies yet from wellfound" in to_markdown(weekly_summary(rows, date(2026, 12, 19)))


def test_cli_weekly(tmp_path, capsys):
    import csv

    tracker = tmp_path / "apps.csv"
    with tracker.open("w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(ROWS[0]))
        writer.writeheader()
        writer.writerows(ROWS)
    config = tmp_path / "c.toml"
    config.write_text(f'[tracker]\npath = "{tracker}"\n')
    assert main(["--config", str(config), "weekly", "--week-ending", "2026-12-19"]) == 0
    assert "Weekly summary: Dec 13 to Dec 19" in capsys.readouterr().out
