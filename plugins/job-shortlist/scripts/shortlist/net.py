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
_unreachable = {}  # site: failed connections in a row
GIVE_UP_AFTER = 5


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
    host = parts.hostname
    for attempt in range(tries):
        if _unreachable.get(host, 0) >= GIVE_UP_AFTER:
            raise FetchError("could not connect")  # don't wait on a site that is down or blocked
        try:
            with _gate(host):
                request = urllib.request.Request(url, data=data, headers=headers)
                with urllib.request.urlopen(request, timeout=TIMEOUT) as reply:
                    text = reply.read(MAX_BYTES).decode("utf-8", "replace")
                    _unreachable[host] = 0
                    return text
        except urllib.error.HTTPError as e:
            _unreachable[host] = 0
            problem = f"the site answered {e.code}"
            if e.code in (401, 403, 404, 410):
                break  # asking again won't help
        except Exception as e:  # timeouts, DNS, TLS, resets, bad replies
            slow = isinstance(e, TimeoutError) or "timed out" in str(e)
            problem = "the site took too long to answer" if slow else "could not connect"
            _unreachable[host] = _unreachable.get(host, 0) + 1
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
