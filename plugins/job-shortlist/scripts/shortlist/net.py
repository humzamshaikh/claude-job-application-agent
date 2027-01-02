"""Downloads: at most 8 at a time and 2 per site, with a timeout and one retry."""

import concurrent.futures
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

WORKERS, PER_SITE, TIMEOUT = 8, 2, 30
# Public APIs made for reading many boards. Company sites stay at PER_SITE.
API_SITES = {"boards-api.greenhouse.io": 4, "api.ashbyhq.com": 4, "api.lever.co": 4}
MAX_BYTES = 60_000_000
HEADERS = {"User-Agent": "job-shortlist", "Accept": "*/*"}

_lock = threading.Lock()
_gates = {}


class FetchError(Exception):
    pass


def _gate(host):
    with _lock:
        if host not in _gates:
            _gates[host] = threading.Semaphore(API_SITES.get(host, PER_SITE))
        return _gates[host]


def fetch(url, data=None, tries=2):
    """The text at a web address. `data` (bytes) makes it a JSON POST."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise FetchError("not a web address")
    url = urllib.parse.quote(url, safe="%/:=&?~#+!$,;'@()*[]")
    headers = dict(HEADERS, **({"Content-Type": "application/json"} if data else {}))
    for attempt in range(tries):
        try:
            with _gate(parts.hostname):
                request = urllib.request.Request(url, data=data, headers=headers)
                with urllib.request.urlopen(request, timeout=TIMEOUT) as reply:
                    return reply.read(MAX_BYTES).decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            problem = f"the site answered {e.code}"
            if e.code in (401, 403, 404, 410):
                break  # asking again won't help
        except Exception as e:  # timeouts, DNS, TLS, resets, bad replies
            reason = getattr(e, "reason", None) or e
            problem = f"could not connect ({reason or type(e).__name__})"
        if attempt + 1 < tries:
            time.sleep(2)
    raise FetchError(problem)


def each(function, items):
    """Run function(item) for all items at once. Yields (item, result, error)."""
    with concurrent.futures.ThreadPoolExecutor(WORKERS) as pool:
        futures = [(item, pool.submit(function, item)) for item in items]
        for item, future in futures:
            try:
                yield item, future.result(), None
            except Exception as e:
                yield item, None, str(e) or type(e).__name__
