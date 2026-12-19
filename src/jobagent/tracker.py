"""Application tracker (CSV file or Google Sheet): read, append, update, find stale applications."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Protocol

from jobagent.config import TrackerConfig
from jobagent.filters import AppliedIndex, job_key, normalize_url

FIELDS = [
    "Company", "Role", "Type", "Location", "Job Link", "Date Applied", "Status", "Notes",
    "Contact", "Next Step", "Next Step Date", "Source",
]  # fmt: skip

OPEN_STATUS = "Applied"


class Tracker(Protocol):
    def rows(self) -> list[dict[str, str]]: ...
    def append(self, row: dict[str, str]) -> None: ...
    def update(self, index: int, row: dict[str, str]) -> None: ...


def _clean(row: dict[str, Any]) -> dict[str, str]:
    return {str(k): str(v or "").strip() for k, v in row.items() if k}


class CsvTracker:
    """A local CSV file (the default)."""

    def __init__(self, path: str | Path):
        self.path = Path(path)

    def rows(self) -> list[dict[str, str]]:
        if not self.path.exists():
            return []
        with self.path.open(newline="", encoding="utf-8") as handle:
            return [_clean(row) for row in csv.DictReader(handle)]

    def append(self, row: dict[str, str]) -> None:
        new_file = not self.path.exists() or self.path.stat().st_size == 0
        with self.path.open("a", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=FIELDS, extrasaction="ignore")
            if new_file:
                writer.writeheader()
            writer.writerow({f: row.get(f, "") for f in FIELDS})

    def update(self, index: int, row: dict[str, str]) -> None:
        rows = self.rows()
        rows[index] = row
        with self.path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=FIELDS, extrasaction="ignore")
            writer.writeheader()
            for r in rows:
                writer.writerow({f: r.get(f, "") for f in FIELDS})


class Worksheet(Protocol):
    """The subset of gspread's Worksheet API that SheetsTracker uses."""

    def get_all_records(self) -> list[dict[str, Any]]: ...
    def row_values(self, row: int) -> list[str]: ...
    def append_row(self, values: list[str], value_input_option: str = ...) -> Any: ...
    def update(self, range_name: str, values: list[list[str]], **kwargs: Any) -> Any: ...


class SheetsTracker:
    """A Google Sheet whose first row holds the column headers (see FIELDS).

    Needs the optional ``gspread`` dependency (``pip install "jobagent[sheets]"``) and a
    Google service account that the sheet is shared with. Tests pass a fake worksheet.
    """

    def __init__(self, worksheet: Worksheet):
        self.ws = worksheet
        header = [h.strip() for h in worksheet.row_values(1)]
        self.columns = header or list(FIELDS)
        if not header:
            worksheet.update("A1", [list(FIELDS)])

    @classmethod
    def open(cls, sheet_id: str, credentials_file: str, worksheet: str = "") -> SheetsTracker:
        try:
            import gspread  # type: ignore[import-not-found]
        except ImportError as exc:  # pragma: no cover - depends on optional extra
            raise RuntimeError(
                'Google Sheets support needs: pip install "jobagent[sheets]"'
            ) from exc
        book = gspread.service_account(filename=credentials_file).open_by_key(sheet_id)
        return cls(book.worksheet(worksheet) if worksheet else book.sheet1)

    def _values(self, row: dict[str, str]) -> list[str]:
        return [row.get(col, "") for col in self.columns]

    def rows(self) -> list[dict[str, str]]:
        return [_clean(r) for r in self.ws.get_all_records()]

    def append(self, row: dict[str, str]) -> None:
        self.ws.append_row(self._values(row), value_input_option="USER_ENTERED")

    def update(self, index: int, row: dict[str, str]) -> None:
        self.ws.update(f"A{index + 2}", [self._values(row)])  # +1 header, +1 one-based


def open_tracker(cfg: TrackerConfig, path_override: str | None = None) -> Tracker:
    if path_override or cfg.backend == "csv":
        return CsvTracker(path_override or cfg.path)
    if cfg.backend == "gsheets":
        if not cfg.sheet_id or not cfg.credentials_file:
            raise ValueError("gsheets tracker needs sheet_id and credentials_file in [tracker]")
        return SheetsTracker.open(cfg.sheet_id, cfg.credentials_file, cfg.worksheet)
    raise ValueError(f"Unknown tracker backend {cfg.backend!r} (use 'csv' or 'gsheets')")


# ------------------------------------------------------------------ convenience (CSV paths)


def read_rows(path: str | Path) -> list[dict[str, str]]:
    return CsvTracker(path).rows()


def append_row(path: str | Path, row: dict[str, str]) -> None:
    CsvTracker(path).append(row)


# ------------------------------------------------------------------ logic (any backend)


def applied_keys(rows: list[dict[str, str]]) -> set[tuple[str, str]]:
    return {job_key(r.get("Company", ""), r.get("Role", "")) for r in rows if r.get("Company")}


def applied_index(rows: list[dict[str, str]]) -> AppliedIndex:
    """Every tracker row counts (rejected and withdrawn too): you've already applied."""
    return AppliedIndex(
        keys=applied_keys(rows),
        urls={normalize_url(r["Job Link"]) for r in rows if r.get("Job Link")},
    )


def mark_followed_up(
    tracker: Tracker | str | Path, company: str, today: date, role: str | None = None
) -> int:
    """Set Next Step = 'Followed up' on open rows for a company. Returns rows changed."""
    if isinstance(tracker, str | Path):
        tracker = CsvTracker(tracker)
    target_company = job_key(company, "")[0]
    target_role = job_key("", role)[1] if role else None
    changed = 0
    for index, row in enumerate(tracker.rows()):
        if job_key(row.get("Company", ""), "")[0] != target_company:
            continue
        if target_role and job_key("", row.get("Role", ""))[1] != target_role:
            continue
        if row.get("Status") != OPEN_STATUS:
            continue
        row["Next Step"] = "Followed up"
        row["Next Step Date"] = today.isoformat()
        tracker.update(index, row)
        changed += 1
    return changed


@dataclass
class FollowUp:
    company: str
    role: str
    days_since_applied: int
    rule: str  # "due", "second_nudge" or "close_out"
    contact: str
    job_link: str

    def to_dict(self) -> dict[str, object]:
        return self.__dict__.copy()


def _parse(value: str) -> date | None:
    try:
        return date.fromisoformat(value[:10]) if value else None
    except ValueError:
        return None


def find_follow_ups(rows: list[dict[str, str]], today: date, cfg: TrackerConfig) -> list[FollowUp]:
    """Open applications that need a nudge, oldest first."""
    out: list[FollowUp] = []
    for row in rows:
        if row.get("Status") != OPEN_STATUS:
            continue
        applied = _parse(row.get("Date Applied", ""))
        if applied is None:
            continue
        age = (today - applied).days
        followed = "followed up" in row.get("Next Step", "").lower()
        nudged_on = _parse(row.get("Next Step Date", ""))
        if not followed:
            if age < cfg.follow_up_after_days:
                continue
            rule = "due"
        elif nudged_on and (today - nudged_on).days >= cfg.second_nudge_after_days:
            rule = "close_out" if age >= cfg.ghost_after_days else "second_nudge"
        else:
            continue
        out.append(
            FollowUp(
                company=row.get("Company", ""),
                role=row.get("Role", ""),
                days_since_applied=age,
                rule=rule,
                contact=row.get("Contact", ""),
                job_link=row.get("Job Link", ""),
            )
        )
    return sorted(out, key=lambda f: -f.days_since_applied)
