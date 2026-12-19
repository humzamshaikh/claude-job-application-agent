from __future__ import annotations

import html
import re
from datetime import UTC, datetime

_TAG = re.compile(r"<[^>]+>")
_SPACE = re.compile(r"\s+")


def strip_html(text: str) -> str:
    """Turn (possibly double-escaped) HTML into plain text."""
    text = html.unescape(html.unescape(text or ""))
    text = _TAG.sub(" ", text)
    return _SPACE.sub(" ", text).strip()


def from_epoch(seconds: float | int | None) -> datetime | None:
    if seconds is None:
        return None
    return datetime.fromtimestamp(float(seconds), tz=UTC)


def from_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def looks_remote(*texts: str) -> bool:
    return any("remote" in (t or "").lower() for t in texts)
