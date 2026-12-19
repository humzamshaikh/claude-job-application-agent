"""Tiny JSON-over-HTTP helper (stdlib only), injectable for tests."""

from __future__ import annotations

import json
import urllib.request
from collections.abc import Callable
from typing import Any

GetJson = Callable[[str], Any]

USER_AGENT = "jobagent/0.1 (+https://github.com/humzamshaikh/claude-job-application-agent)"


class FetchError(RuntimeError):
    """A source could not be read."""


def get_json(url: str, timeout: float = 30.0) -> Any:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)
    except Exception as exc:  # network, HTTP status, or JSON errors
        raise FetchError(f"{url}: {exc}") from exc
