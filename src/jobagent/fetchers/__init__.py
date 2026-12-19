"""Source fetchers. Each returns a list of normalized Job objects."""

from jobagent.fetchers.boards import fetch_ashby, fetch_greenhouse, fetch_lever, fetch_watchlist
from jobagent.fetchers.hn import fetch_hn_who_is_hiring
from jobagent.fetchers.simplify import fetch_simplify, parse_simplify

__all__ = [
    "fetch_ashby",
    "fetch_greenhouse",
    "fetch_hn_who_is_hiring",
    "fetch_lever",
    "fetch_simplify",
    "fetch_watchlist",
    "parse_simplify",
]
