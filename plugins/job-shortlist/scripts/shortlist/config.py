"""The person's settings. Every filter reads from config.json; nothing about a person is in code."""

import hashlib
import json
import re

from . import UserError

KINDS = ("full-time", "part-time", "internship")
DEGREES = ("none", "high school", "associate", "bachelor", "master", "phd")
BOARDS = ("greenhouse", "lever", "ashby", "workday")

PLACES = {
    "remote_us": (bool, True),
    "anywhere_us": (bool, False),
    "big_us_cities": (bool, False),
    "states": ([str], []),
    "cities": ([str], []),
    "exclude": ([str], []),
}
# key: (type, default). A default of ... means the key is required.
SCHEMA = {
    "version": (int, 1),
    "candidate": {
        "graduation": ((str, type(None)), None),
        "degree": (str, ...),
        "needs_sponsorship": (bool, ...),
        "us_citizen": ((bool, type(None)), None),
        "has_clearance": ((bool, type(None)), None),
        "max_years_experience": (int, ...),
    },
    "job_types": ([str], ...),
    "roles": {"include": ([str], ...), "exclude": ([str], [])},
    "locations": PLACES,
    "locations_during_school": PLACES,
    "min_yearly_pay": (int, 0),
    "skills": {"have": ([str], []), "weak": ([str], [])},
    "excluded_companies": ([str], []),
    "sources": {
        "lists": (bool, True),
        "boards_from_lists": (bool, True),
        "hacker_news": (bool, True),
        "ycombinator": (bool, True),
        "email_alerts": (bool, False),
    },
    "watch": ([dict], []),
    "window_days": (int, 7),
    "limits": {"full-time": (int, 12), "part-time": (int, 5), "internship": (int, 5)},
    "tracker": {"kind": (str, "csv")},
}
WATCH = {"company": (str, ...), "board": (str, ...), "token": (str, ...), "note": (str, "")}
NAMES = {
    str: "text in quotes",
    bool: "true or false",
    int: "a whole number",
    dict: "a group in { }",
    type(None): "null",
}


def _type_ok(value, want):
    if isinstance(want, tuple):
        return any(_type_ok(value, w) for w in want)
    if isinstance(want, list):
        return isinstance(value, list) and all(_type_ok(v, want[0]) for v in value)
    if want is int:
        return isinstance(value, int) and not isinstance(value, bool)
    return isinstance(value, want)


def _describe(want):
    if isinstance(want, tuple):
        return " or ".join(_describe(w) for w in want)
    if isinstance(want, list):
        return f"a list [ ] of {NAMES[want[0]]}"
    return NAMES[want]


def _fill(data, schema, path, problems):
    if not isinstance(data, dict):
        problems.append(f'"{path}" should be {NAMES[dict]}')
        return {}
    dot = f"{path}." if path else ""
    for key in data:
        if key not in schema:
            problems.append(f'"{dot}{key}" is not a setting. Known here: {", ".join(schema)}')
    out = {}
    for key, rule in schema.items():
        name = dot + key
        if isinstance(rule, dict):
            if key == "locations_during_school" and data.get(key) is None:
                out[key] = None
            else:
                out[key] = _fill(data.get(key, {}), rule, name, problems)
            continue
        want, default = rule
        if key not in data:
            if default is ...:
                problems.append(f'"{name}" is missing. It should be {_describe(want)}')
            out[key] = None if default is ... else default
        elif not _type_ok(data[key], want):
            problems.append(f'"{name}" should be {_describe(want)}')
            out[key] = None
        else:
            out[key] = data[key]
    return out


def _check_values(cfg, problems):
    who = cfg["candidate"]
    grad = who.get("graduation")
    if isinstance(grad, str) and not re.fullmatch(r"20\d\d-(0[1-9]|1[0-2])", grad):
        problems.append('"candidate.graduation" should look like "2027-06", or null')
    if isinstance(who.get("degree"), str) and who["degree"] not in DEGREES:
        problems.append(f'"candidate.degree" should be one of: {", ".join(DEGREES)}')
    for kind in cfg["job_types"] or []:
        if kind not in KINDS:
            problems.append(f'"job_types" has "{kind}". Use only: {", ".join(KINDS)}')
    if cfg["job_types"] == []:
        problems.append('"job_types" is empty, so no job could ever match')
    if cfg["roles"].get("include") == []:
        problems.append('"roles.include" is empty, so no job could ever match')
    for group in ("locations", "locations_during_school"):
        places = cfg[group]
        if not places:
            continue
        for state in places.get("states") or []:
            if state.upper() not in STATE_CODES.values():
                problems.append(f'"{group}.states" has "{state}". Use two letters, such as "TX"')
        if not any(
            places.get(k) for k in ("remote_us", "anywhere_us", "big_us_cities", "states", "cities")
        ):
            problems.append(f'"{group}" allows no place at all')
    if isinstance(cfg["window_days"], int) and not 1 <= cfg["window_days"] <= 60:
        problems.append('"window_days" should be between 1 and 60')
    if cfg["tracker"].get("kind") not in ("csv", None):
        problems.append('"tracker.kind" can only be "csv" in this version')
    watch = []
    for n, entry in enumerate(cfg["watch"] or [], 1):
        entry = _fill(entry, WATCH, f"watch #{n}", problems)
        if entry.get("board") and entry["board"] not in BOARDS:
            problems.append(f'"watch #{n}.board" should be one of: {", ".join(BOARDS)}')
        watch.append(entry)
    cfg["watch"] = watch


def parse(text):
    try:
        data = json.loads(text)
    except ValueError as e:
        raise UserError(f"config.json is not valid JSON: {e}") from None
    problems = []
    cfg = _fill(data, SCHEMA, "", problems)
    if not problems:
        _check_values(cfg, problems)
    if problems:
        raise UserError("config.json needs fixing:\n" + "\n".join(f"- {p}" for p in problems))
    for group in ("locations", "locations_during_school"):
        if cfg[group]:
            cfg[group]["states"] = [s.upper() for s in cfg[group]["states"]]
    grad = cfg["candidate"]["graduation"]
    cfg["candidate"]["grad"] = (int(grad[:4]), int(grad[5:])) if grad else None
    return cfg


def load(home):
    path = home / "config.json"
    if not path.exists():
        raise UserError(f"No settings found in {home}. Run the setup skill first.")
    return parse(path.read_text(encoding="utf-8-sig"))


def screen_text(home):
    """What the person wrote in screen.md, without the template's comments. Empty: no screening."""
    path = home / "screen.md"
    if not path.exists():
        return ""
    text = re.sub(r"<!--.*?-->", "", path.read_text(encoding="utf-8-sig"), flags=re.S)
    return "\n".join(x for x in text.splitlines() if x.strip() and not x.startswith("#")).strip()


def fingerprint(*parts):
    text = json.dumps(parts, sort_keys=True, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


STATE_CODES = dict(
    zip(
        (
            "alabama|alaska|arizona|arkansas|california|colorado|connecticut|delaware|florida|"
            "georgia|hawaii|idaho|illinois|indiana|iowa|kansas|kentucky|louisiana|maine|maryland|"
            "massachusetts|michigan|minnesota|mississippi|missouri|montana|nebraska|nevada|"
            "new hampshire|new jersey|new mexico|new york|north carolina|north dakota|ohio|"
            "oklahoma|oregon|pennsylvania|rhode island|south carolina|south dakota|tennessee|texas|"
            "utah|vermont|virginia|washington|west virginia|wisconsin|wyoming|district of columbia"
        ).split("|"),
        (
            "AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV "
            "NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC"
        ).split(),
    )
)
