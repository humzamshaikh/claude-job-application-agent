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


PostJson = Callable[[str, dict[str, Any]], Any]


def post_json(url: str, body: dict[str, Any], timeout: float = 30.0) -> Any:
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode(),
        headers={
            "User-Agent": USER_AGENT,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)
    except Exception as exc:
        raise FetchError(f"{url}: {exc}") from exc
