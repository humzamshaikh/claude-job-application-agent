from __future__ import annotations

from datetime import date
from pathlib import Path

from jobagent.config import TrackerConfig
from jobagent.tracker import (
    FIELDS,
    append_row,
    applied_keys,
    find_follow_ups,
    mark_followed_up,
    read_rows,
)

from .conftest import FIXTURES


def test_follow_up_rules():
    rows = read_rows(FIXTURES / "applications.csv")
    due = find_follow_ups(rows, date(2026, 12, 21), TrackerConfig())
    by_company = {f.company: f for f in due}
    assert by_company["Contoso Cloud"].rule == "due"  # 31 days, never followed up
    assert "Adatum" not in by_company  # only 11 days
    assert by_company["Woodgrove"].rule == "close_out"  # followed up 31 days ago, applied 50 ago
    assert "Proseware" not in by_company  # followed up 9 days ago
    assert "Graphic Design Institute" not in by_company  # rejected
    assert [f.company for f in due] == ["Woodgrove", "Contoso Cloud"]  # oldest first


def test_second_nudge_before_ghost_threshold():
    rows = [
        {
            "Company": "A",
            "Role": "SWE",
            "Status": "Applied",
            "Date Applied": "2026-11-20",
            "Next Step": "Followed up",
            "Next Step Date": "2026-12-05",
        }
    ]
    (f,) = find_follow_ups(rows, date(2026, 12, 21), TrackerConfig())
    assert f.rule == "second_nudge"


def test_append_and_mark_followed_up(tmp_path: Path):
    path = tmp_path / "apps.csv"
    append_row(
        path, {"Company": "Acme", "Role": "SWE", "Status": "Applied", "Date Applied": "2026-12-01"}
    )
    append_row(
        path, {"Company": "Beta", "Role": "SWE", "Status": "Applied", "Date Applied": "2026-12-01"}
    )
    assert path.read_text().splitlines()[0] == ",".join(FIELDS)
    assert mark_followed_up(path, "acme inc", date(2026, 12, 21)) == 1
    rows = read_rows(path)
    assert rows[0]["Next Step"] == "Followed up" and rows[0]["Next Step Date"] == "2026-12-21"
    assert rows[1]["Next Step"] == ""
    assert mark_followed_up(path, "Nobody", date(2026, 12, 21)) == 0


def test_applied_keys_normalize():
    keys = applied_keys([{"Company": "Contoso Cloud", "Role": "Associate Software Engineer"}])
    assert ("contoso cloud", "associate software engineer") in keys


def test_missing_file_is_empty(tmp_path: Path):
    assert read_rows(tmp_path / "none.csv") == []


class FakeWorksheet:
    """Mimics the gspread Worksheet calls SheetsTracker makes."""

    def __init__(self, values: list[list[str]]):
        self.values = values

    def row_values(self, row: int) -> list[str]:
        return list(self.values[row - 1]) if len(self.values) >= row else []

    def get_all_records(self):
        header, *body = self.values
        return [dict(zip(header, r, strict=False)) for r in body]

    def append_row(self, values, value_input_option="RAW"):
        self.values.append(list(values))

    def update(self, range_name, values, **kwargs):
        row = int(range_name[1:]) - 1
        while len(self.values) <= row:
            self.values.append([])
        self.values[row] = list(values[0])


def test_sheets_tracker_round_trip():
    from jobagent.tracker import SheetsTracker

    ws = FakeWorksheet([])
    tracker = SheetsTracker(ws)
    assert ws.values[0] == FIELDS  # header written to an empty sheet
    tracker.append(
        {"Company": "Acme", "Role": "SWE", "Status": "Applied", "Date Applied": "2026-11-01"}
    )
    tracker.append(
        {"Company": "Beta", "Role": "SWE", "Status": "Rejected", "Date Applied": "2026-11-01"}
    )
    assert [r["Company"] for r in tracker.rows()] == ["Acme", "Beta"]

    assert mark_followed_up(tracker, "Acme", date(2026, 12, 21)) == 1
    acme = tracker.rows()[0]
    assert acme["Next Step"] == "Followed up" and acme["Next Step Date"] == "2026-12-21"
    assert find_follow_ups(tracker.rows(), date(2026, 12, 21), TrackerConfig()) == []


def test_sheets_tracker_respects_existing_column_order():
    from jobagent.tracker import SheetsTracker

    ws = FakeWorksheet([["Status", "Company", "Role"]])
    SheetsTracker(ws).append({"Company": "Acme", "Role": "SWE", "Status": "Applied"})
    assert ws.values[1] == ["Applied", "Acme", "SWE"]


def test_open_tracker_validates_backend():
    import pytest

    from jobagent.tracker import CsvTracker, open_tracker

    assert isinstance(open_tracker(TrackerConfig(path="x.csv")), CsvTracker)
    with pytest.raises(ValueError, match="sheet_id"):
        open_tracker(TrackerConfig(backend="gsheets"))
    with pytest.raises(ValueError, match="Unknown"):
        open_tracker(TrackerConfig(backend="excel"))
