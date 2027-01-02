"""Where postings come from. Each reader takes `fetch`, so tests can pass saved pages instead."""

import datetime as dt
import html
import json
import re
import time
import urllib.parse

from . import UserError, filters, identity, places

RAW = "https://raw.githubusercontent.com/"
# The addresses contain a year. When one stops working, `doctor` names it and this table is the
# only place to change.
LISTS = [
    {
        "name": "SimplifyJobs new grad list",
        "kind": "full-time",
        "format": "json",
        "url": RAW + "SimplifyJobs/New-Grad-Positions/dev/.github/scripts/listings.json",
    },
    {
        "name": "SimplifyJobs internship list",
        "kind": "internship",
        "format": "json",
        "url": RAW + "SimplifyJobs/Summer2027-Internships/dev/.github/scripts/listings.json",
    },
    {
        "name": "vanshb03 new grad list",
        "kind": "full-time",
        "format": "json",
        "url": RAW + "vanshb03/New-Grad-2027/dev/.github/scripts/listings.json",
    },
    {
        "name": "speedyapply new grad list",
        "kind": "full-time",
        "format": "table",
        "url": RAW + "speedyapply/2027-SWE-College-Jobs/main/NEW_GRAD_USA.md",
    },
]
HN_SEARCH = (
    "https://hn.algolia.com/api/v1/search_by_date"
    "?tags=story,author_whoishiring&query=who%20is%20hiring"
)
HN_ITEM = "https://hn.algolia.com/api/v1/items/{}"
BOARD_LINKS = [
    ("greenhouse", r"(?:job-)?boards\.(?:eu\.)?greenhouse\.io/(?!embed)([\w-]+)"),
    ("greenhouse", r"greenhouse\.io/embed/job_(?:board|app)\?(?:.*&)?for=([\w-]+)"),
    ("lever", r"jobs\.lever\.co/([\w.-]+)"),
    ("ashby", r"jobs\.ashbyhq\.com/([\w.%-]+)"),
    (
        "workday",
        r"([\w-]+\.wd\d+\.myworkdayjobs\.com/(?:[a-z]{2}-[A-Za-z]{2}/)?(?!job/)[\w-]+)",
    ),
]
WORKDAY_JOB = re.compile(
    r"https://(([\w-]+)\.wd\d+\.myworkdayjobs\.com)/(?:[a-z]{2}-[A-Za-z]{2}/)?([^/]+)(/job/[^?#]+)"
)
BOARDS_SEEN_WITHIN_DAYS = 60


def plain(text):
    """HTML (sometimes escaped twice) to plain text, keeping line breaks."""
    text = html.unescape(html.unescape(text or ""))
    text = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", text)
    text = re.sub(r"(?i)</(p|li|h\d|div|ul|ol|tr)>|<br\s*/?>|<(p|li|h\d)\b[^>]*>", "\n", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"[ \t\xa0]+", " ", text)
    return re.sub(r"\s*\n\s*", "\n", text).strip()


def stamp(value):
    """An ISO date to seconds, or None."""
    m = re.match(
        r"(\d{4}-\d\d-\d\d)(?:[T ](\d\d:\d\d:\d\d)(?:\.\d+)?(Z|[+-]\d\d:?\d\d)?)?", value or ""
    )
    if not m:
        return None
    zone = (m[3] or "+00:00").replace("Z", "+00:00")
    zone = zone if ":" in zone else zone[:3] + ":" + zone[3:]
    return dt.datetime.fromisoformat(f"{m[1]}T{m[2] or '00:00:00'}{zone}").timestamp()


def job(source, company, title, url, locations, posted, text="", **extra):
    return dict(
        source=source,
        company=plain(company) or "Unknown company",
        title=plain(title),
        url=url or "",
        locations=[x.strip() for x in locations if x and x.strip()],
        posted=posted,
        text=text or "",
        **extra,
    )


# ---------- lists on GitHub ----------
def read_list(spec, fetch, now):
    text = fetch(spec["url"])
    if spec["format"] == "table":
        return list(_table(spec, text, now))
    out = []
    for x in json.loads(text):
        if not x.get("active") or x.get("is_visible") is False:
            continue
        out.append(
            job(
                spec["name"],
                x.get("company_name"),
                x.get("title"),
                x.get("url"),
                x.get("locations") or [],
                x.get("date_posted"),
                category=x.get("category") or "",
                degrees=x.get("degrees") or [],
                terms=x.get("terms") or [],
                sponsorship=x.get("sponsorship") or "",
                list_kind=spec["kind"],
            )
        )
    return out


def _table(spec, text, now):
    for line in text.splitlines():
        age = re.search(r"\|\s*(\d+)d\s*\|", line)
        links = re.findall(r'href="([^"]+)"', line)
        cells = [plain(re.sub(r"\*", "", c)) for c in line.split("|")]
        if not (line.startswith("|") and age and links and len(cells) > 4):
            continue
        pay = cells[4] if cells[4].startswith("$") else ""
        yield job(
            spec["name"],
            cells[1],
            cells[2],
            links[-1],
            [cells[3]],
            now - int(age.group(1)) * 86400,
            pay=pay,
            list_kind=spec["kind"],
        )


# ---------- company boards ----------
def board_from_link(url):
    """(board, token) for a careers link we can read, or None."""
    for board, pattern in BOARD_LINKS:
        m = re.search(pattern, url or "", re.I)
        if m:
            token = m.group(1)
            if board == "workday":
                host, *_, site = token.split("/")
                return board, f"{host.lower()}/{site}"
            return board, urllib.parse.unquote(token)
    return None


def read_board(company, board, token, source, fetch, want=None, now=None):
    safe = urllib.parse.quote(token, safe="")
    if board == "greenhouse":
        url = f"https://boards-api.greenhouse.io/v1/boards/{safe}/jobs?content=true"
        return [
            job(
                source,
                company,
                x.get("title"),
                x.get("absolute_url"),
                [(x.get("location") or {}).get("name")],
                stamp(x.get("first_published") or x.get("updated_at")),
                plain(x.get("content")),
            )
            for x in json.loads(fetch(url))["jobs"]
        ]
    if board == "lever":
        out = []
        for x in json.loads(fetch(f"https://api.lever.co/v0/postings/{safe}?mode=json")):
            where = x.get("categories") or {}
            parts = [x.get("descriptionPlain") or plain(x.get("description"))]
            parts += [
                f"{s.get('text', '')}\n{plain(s.get('content'))}" for s in x.get("lists") or []
            ]
            parts.append(x.get("additionalPlain") or "")
            out.append(
                job(
                    source,
                    company,
                    x.get("text"),
                    x.get("hostedUrl"),
                    where.get("allLocations") or [where.get("location")],
                    (x.get("createdAt") or 0) / 1000 or None,
                    "\n".join(parts),
                    employment=where.get("commitment") or "",
                )
            )
        return out
    if board == "ashby":
        out = []
        for x in json.loads(fetch(f"https://api.ashbyhq.com/posting-api/job-board/{safe}"))["jobs"]:
            if x.get("isListed") is False:
                continue
            where = [x.get("location")]
            where += [s.get("location") for s in x.get("secondaryLocations") or []]
            if x.get("isRemote"):
                where.append("Remote")
            out.append(
                job(
                    source,
                    company,
                    x.get("title"),
                    x.get("jobUrl"),
                    where,
                    stamp(x.get("publishedAt")),
                    x.get("descriptionPlain") or plain(x.get("descriptionHtml")),
                    employment=x.get("employmentType") or "",
                )
            )
        return out
    return read_workday(company, token, source, fetch, want, now)


class Board(list):
    """Jobs from one board. `total` is how many it says it has, when not all were read."""

    total = 0


def read_workday(company, token, source, fetch, want=None, now=None, most=1000):
    """Full text is read only for titles `want` accepts, one extra request each."""
    parts = token.replace("https://", "").strip("/").split("/")
    if len(parts) != 2 or ".myworkdayjobs.com" not in parts[0]:
        raise ValueError("a Workday token looks like company.wd5.myworkdayjobs.com/SiteName")
    host, site = parts
    api = f"https://{host}/wday/cxs/{host.split('.')[0]}/{site}"
    now = now or time.time()
    out, offset, total = Board(), 0, 1
    while offset < min(total, most):
        ask = {"appliedFacets": {}, "limit": 20, "offset": offset, "searchText": ""}
        page = json.loads(fetch(f"{api}/jobs", json.dumps(ask).encode()))
        total = page.get("total") or total if offset == 0 else total
        found = page.get("jobPostings") or []
        if not found:
            break
        offset += 20
        for x in found:
            path, title = x.get("externalPath") or "", x.get("title") or ""
            age = re.search(r"today|yesterday|(\d+)\+? days", x.get("postedOn") or "", re.I)
            days = None
            if age:
                days = int(age[1]) if age[1] else int(age[0].lower() == "yesterday")
            item = job(
                source,
                company,
                title,
                f"https://{host}/{site}{path}",
                [x.get("locationsText")],
                now - days * 86400 if days is not None else None,
            )
            if want is None or want(title):
                try:
                    item = dict(item, **_workday_details(fetch(f"{api}{path}"), item))
                except Exception:
                    pass  # keep the title and link; the digest says the text wasn't read
            out.append(item)
    out.total = total if total > most else 0
    return out


def _workday_details(text, item):
    info = json.loads(text)["jobPostingInfo"]
    where = [info.get("location")] + (info.get("additionalLocations") or [])
    if "remote" in (info.get("remoteType") or "").lower():
        where.append("Remote")
    return {
        "text": plain(info.get("jobDescription")),
        "locations": [w for w in where if w] or item["locations"],
        "posted": stamp(info.get("startDate")) or item["posted"],
        "employment": info.get("timeType") or "",
    }


# ---------- Hacker News ----------
def read_hacker_news(roles, fetch):
    hits = json.loads(fetch(HN_SEARCH)).get("hits") or []
    thread = next(
        (h["objectID"] for h in hits if "who is hiring" in (h.get("title") or "").lower()), None
    )
    if not thread:
        raise ValueError("no Who is hiring thread found")
    out = []
    for x in json.loads(fetch(HN_ITEM.format(thread))).get("children") or []:
        text = plain(x.get("text"))
        parts = [p.strip() for p in text.split("\n")[0][:400].split("|") if p.strip()]
        if len(parts) < 2 or not filters.matches_role(text, roles):
            continue  # not a posting, or nothing in it for this person
        rest = parts[1:]
        title = next((p for p in rest if filters.matches_role(p, roles)), None)
        where = [
            p
            for p in rest
            if p != title and (places.read(p)[0] or re.search(r"\bremote\b", p, re.I))
        ]
        named = next((p for p in rest if filters.TECH_WORD.search(p)), None)
        out.append(
            job(
                "Hacker News",
                parts[0][:80],
                (title or named or "Several roles, see the post")[:120],
                f"https://news.ycombinator.com/item?id={x.get('id')}",
                where,
                x.get("created_at_i"),
                text,
                role_in_text=not title,
            )
        )
    return out


# ---------- full text for jobs that only came with a title ----------
def read_posting(url, fetch):
    """{"text": ...} and maybe locations for one posting, from Workday or a JobPosting block."""
    m = WORKDAY_JOB.match(url)
    if m:
        item = {"locations": [], "posted": None}
        details = _workday_details(
            fetch(f"https://{m[1]}/wday/cxs/{m[2]}/{m[3]}{m[4].replace('/apply', '')}"), item
        )
        return {k: details[k] for k in ("text", "locations", "employment") if details[k]}
    return read_job_block(fetch(url))


def read_job_block(page):
    """The schema.org JobPosting that many career pages carry for search engines."""
    blocks = re.findall(r"(?is)<script[^>]*application/ld\+json[^>]*>(.*?)</script>", page or "")
    for block in blocks:
        try:
            data = json.loads(block.strip(), strict=False)
        except ValueError:
            continue
        queue = [data]
        while queue:
            x = queue.pop(0)
            if isinstance(x, list):
                queue += x
            elif isinstance(x, dict):
                if "JobPosting" in str(x.get("@type")) and x.get("description"):
                    return _from_block(x)
                queue += [v for v in x.values() if isinstance(v, (dict, list))]
    return {}


def _from_block(x):
    where = x.get("jobLocation") or []
    found = []
    for place in where if isinstance(where, list) else [where]:
        address = place.get("address") if isinstance(place, dict) else None
        if isinstance(address, str):
            found.append(address)
        elif isinstance(address, dict):
            country = address.get("addressCountry")
            country = country.get("name") if isinstance(country, dict) else country
            bits = [address.get("addressLocality"), address.get("addressRegion"), country]
            found.append(", ".join(str(b) for b in bits if b))
    if x.get("jobLocationType") == "TELECOMMUTE":
        found.append("Remote")
    kind = x.get("employmentType") or ""
    return {
        "text": plain(str(x["description"])),
        "page_locations": [f for f in found if f],
        "employment": " ".join(kind) if isinstance(kind, list) else str(kind),
    }


# ---------- everything ----------
def gather(cfg, fetch, each, now=None):
    """(jobs, problems, counts). Problems name every source that couldn't be read."""
    now = now or time.time()
    use, kinds = cfg["sources"], set(cfg["job_types"])
    jobs, problems, read = [], [], 0
    tasks = []
    if use["lists"]:
        for spec in LISTS:
            # The internship list is also where part-time and school-year work shows up.
            if spec["kind"] in kinds or (spec["kind"] == "internship" and "part-time" in kinds):
                tasks.append((spec["name"], lambda s=spec: read_list(s, fetch, now)))
    if use["hacker_news"]:
        tasks.append(("Hacker News", lambda: read_hacker_news(cfg["roles"]["include"], fetch)))
    if not tasks and not cfg["watch"]:
        raise UserError("Every source is turned off in config.json, so there is nothing to read.")
    for (name, _), found, error in each(lambda t: t[1](), tasks):
        if error:
            problems.append(f"{name}: {error}")
        else:
            read += 1
            jobs += found
            if not found:
                problems.append(f"{name}: it opened, but had no jobs in it")

    def want(title):
        return filters.matches_role(title, cfg["roles"]["include"])

    boards = {
        (w["board"], w["token"].lower()): (w["company"], w["token"], "Watched company", w["note"])
        for w in cfg["watch"]
    }
    watched = set(boards)
    if use["boards_from_lists"]:
        for j in jobs:
            if (j["posted"] or 0) < now - BOARDS_SEEN_WITHIN_DAYS * 86400:
                continue
            found = board_from_link(j["url"])
            if found and found[0] != "workday":  # a whole Workday site takes too many requests
                key = (found[0], found[1].lower())
                boards.setdefault(key, (j["company"], found[1], "Company board", ""))

    def one(item):
        (board, _), (company, token, source, _) = item
        return read_board(company, board, token, source, fetch, want, now)

    failed = []
    for (key, (company, _, _, note)), found, error in each(one, list(boards.items())):
        if error:
            failed.append(company)
            if key in watched:
                problems.append(f"{company} (watched, {key[0]}): {error}")
            continue
        read += 1
        if getattr(found, "total", 0) and key in watched:
            problems.append(
                f"{company} (watched): only the first {len(found)} of {found.total} jobs were read"
            )
        for j in found:
            j["watched"], j["watch_note"] = key in watched, note
        jobs += found
    others = [c for c in failed if c not in {w["company"] for w in cfg["watch"]}]
    if others:
        names = ", ".join(sorted(set(others))[:8])
        more = f" and {len(set(others)) - 8} more" if len(set(others)) > 8 else ""
        problems.append(f"{len(others)} company boards found in the lists: {names}{more}")
    return (
        jobs,
        problems,
        {"sources_read": read, "boards": len(boards), "boards_failed": failed},
    )


def add_text(jobs, pool, fetch, each, most=200):
    """Find the full text for jobs that came with only a title."""
    known = {}
    for p in pool:
        if p["text"]:
            known.setdefault(identity.job_id(p["url"]), p)
    missing = []
    for j in jobs:
        if j["text"] or not j["url"]:
            continue
        same = known.get(identity.job_id(j["url"]))
        if same:
            j["text"], j["employment"] = same["text"], same.get("employment", "")
        else:
            missing.append(j)
    failed = 0
    for j, found, error in each(lambda j: read_posting(j["url"], fetch), missing[:most]):
        failed += bool(error)
        if found and found.get("text"):
            where = found.pop("page_locations", None)
            j.update(found)
            if where and not j["locations"]:
                j["locations"] = where
    return failed
