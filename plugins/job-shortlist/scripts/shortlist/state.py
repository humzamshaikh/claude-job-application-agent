"""What the plugin remembers between runs: shown jobs, company decisions, saved digests.

Only jobs that were shown, or that the digest run read and dropped, are remembered. Jobs the script
filtered out are judged again each run, so loosening a setting brings them back.
"""

import csv
import datetime as dt
import json
import os
import re
import tempfile

from . import UserError, identity

KEEP_DAYS = 90
FIELDS = [
    "company",
    "role",
    "type",
    "location",
    "date_applied",
    "status",
    "next_step",
    "next_step_date",
    "source",
    "link",
    "resume",
    "notes",
]
STATUSES = (
    "Applied",
    "OA",
    "Recruiter Screen",
    "Interviewing",
    "Offer",
    "Rejected",
    "Withdrawn",
    "Ghosted",
)


def write(path, text):
    """Write a whole file or nothing, so a crash can't leave half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp-")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.replace(temp, str(path))
    except BaseException:
        os.unlink(temp)
        raise


def load(home, name, default):
    path = home / "state" / name
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        raise UserError(f"{path} is damaged. Rename or delete it, then run this again.") from None


def save(home, name, value):
    write(home / "state" / name, json.dumps(value, indent=1, sort_keys=True, ensure_ascii=False))


# ---------- shown and dropped jobs ----------
def seen_keys(home, settings, today):
    """Keys of jobs not to show again. A dropped job counts only while settings are unchanged."""
    oldest = (today - dt.timedelta(days=KEEP_DAYS)).isoformat()
    seen = load(home, "seen.json", {})
    return {
        key
        for key, entry in seen.items()
        if entry["date"] >= oldest and entry.get("settings") in (None, settings)
    }


def remember(home, shown, dropped, settings, today):
    oldest = (today - dt.timedelta(days=KEEP_DAYS)).isoformat()
    seen = {k: v for k, v in load(home, "seen.json", {}).items() if v["date"] >= oldest}
    for job in dropped:
        for key in identity.keys(job):
            seen[key] = {"date": today.isoformat(), "settings": settings}
    for job in shown:
        for key in identity.keys(job):
            seen[key] = {"date": today.isoformat()}
    save(home, "seen.json", seen)


# ---------- company decisions ----------
def verdicts(home, screen):
    """Saved decisions. They expire if the person changes what they want to avoid."""
    saved = load(home, "companies.json", {})
    return {k: v for k, v in saved.items() if v.get("screen") == screen}


def save_verdict(home, screen, company, verdict, reason, today):
    saved = load(home, "companies.json", {})
    saved[identity.company_key(company)] = {
        "name": company,
        "verdict": verdict,
        "reason": reason,
        "date": today.isoformat(),
        "screen": screen,
    }
    save(home, "companies.json", saved)


# ---------- digests ----------
def digest_path(home, date=None):
    folder = home / "digests"
    if date:
        if not re.fullmatch(r"\d{4}-\d\d-\d\d", date):
            raise UserError("Write the date like 2027-01-05.")
        path = folder / f"{date}.json"
        if not path.exists():
            raise UserError(f"There is no digest for {date}.")
        return path
    found = sorted(folder.glob("????-??-??.json"))
    if not found:
        raise UserError("There is no saved digest yet. Run the digest skill first.")
    return found[-1]


def pick(home, numbers, date=None):
    path = digest_path(home, date)
    jobs = {j["n"]: j for j in json.loads(path.read_text(encoding="utf-8"))["jobs"]}
    missing = [n for n in numbers if n not in jobs]
    if missing:
        raise UserError(
            f"The digest for {path.stem} has no number {', '.join(map(str, missing))}. "
            f"It goes from 1 to {max(jobs) if jobs else 0}."
        )
    return path.stem, [jobs[n] for n in numbers]


# ---------- tracker ----------
def read_tracker(home):
    path = home / "tracker.csv"
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if rows and not {"company", "role", "link"} <= set(rows[0]):
        raise UserError("tracker.csv needs the columns company, role and link in its first row.")
    return rows


def _write_tracker(home, rows):
    import io

    columns = FIELDS + [c for c in (rows[0] if rows else {}) if c and c not in FIELDS]
    out = io.StringIO()
    writer = csv.DictWriter(out, columns, restval="", extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    write(home / "tracker.csv", out.getvalue())


def _cell(value):
    """Posting text must not run as a formula when the file is opened in a spreadsheet."""
    value = " ".join(str(value or "").split())
    return "'" + value if value[:1] in ("=", "+", "-", "@") else value


def log(home, row):
    rows = read_tracker(home)
    new = {"company": row["company"], "title": row["role"], "url": row.get("link")}
    for old in rows:
        same = {"company": old["company"], "title": old["role"], "url": old["link"]}
        if identity.keys(new) & identity.keys(same):
            raise UserError(
                f"{old['company']}, {old['role']} is already in the tracker "
                f"(applied {old.get('date_applied') or 'on an unknown date'})."
            )
    rows.append({k: _cell(row.get(k)) for k in FIELDS})
    _write_tracker(home, rows)


def set_status(home, company, status, role=None, next_step=None, next_date=None):
    rows = read_tracker(home)
    want = identity.company_key(company)
    found = [
        r
        for r in rows
        if identity.company_key(r["company"]) == want
        and (not role or role.lower() in r["role"].lower())
    ]
    if not found:
        raise UserError(f"No application to {company} in the tracker.")
    if len(found) > 1:
        roles = "; ".join(r["role"] for r in found)
        raise UserError(f"{company} has several applications: {roles}. Add --role to pick one.")
    found[0]["status"] = status
    found[0]["next_step"] = _cell(next_step)
    found[0]["next_step_date"] = _cell(next_date)
    _write_tracker(home, rows)
    return found[0]
