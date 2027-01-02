"""Deciding whether a posting's location is one the person wants."""

import re

from .config import STATE_CODES

ANY_CODE = "|".join(STATE_CODES.values())
NAME = re.compile(rf"\b({'|'.join(sorted(STATE_CODES, key=len, reverse=True))})\b", re.I)
US = re.compile(r"\bU\.?S\.?(A\.?)?(?![A-Za-z])|(?i:united states)")
SEVERAL = re.compile(r"\d+ locations|multiple|various locations|several locations", re.I)

BIG_CITIES = {
    "san diego": "CA", "san francisco": "CA", "los angeles": "CA", "san jose": "CA",
    "bay area": "CA", "sf": "CA", "silicon valley": "CA", "nyc": "NY", "new york city": "NY",
    "new york": "NY", "seattle": "WA", "austin": "TX", "dallas": "TX", "houston": "TX",
    "san antonio": "TX", "boston": "MA", "chicago": "IL", "atlanta": "GA", "denver": "CO",
    "philadelphia": "PA", "pittsburgh": "PA", "phoenix": "AZ", "miami": "FL", "orlando": "FL",
    "tampa": "FL", "portland": "OR", "minneapolis": "MN", "detroit": "MI", "charlotte": "NC",
    "raleigh": "NC", "nashville": "TN", "salt lake city": "UT", "las vegas": "NV",
    "baltimore": "MD", "columbus": "OH", "indianapolis": "IN", "kansas city": "MO KS",
    "st. louis": "MO", "st louis": "MO", "milwaukee": "WI", "sacramento": "CA",
}  # fmt: skip
OTHER_CITIES = {
    "palo alto": "CA", "mountain view": "CA", "sunnyvale": "CA", "santa clara": "CA",
    "menlo park": "CA", "cupertino": "CA", "redwood city": "CA", "san mateo": "CA",
    "oakland": "CA", "irvine": "CA", "santa monica": "CA", "bellevue": "WA", "redmond": "WA",
    "brooklyn": "NY", "manhattan": "NY", "boulder": "CO", "ann arbor": "MI", "plano": "TX",
}  # fmt: skip
CITY_STATES = {**BIG_CITIES, **OTHER_CITIES}

COUNTRIES = re.compile(
    r"\b(canada|united kingdom|great britain|england|scotland|wales|ireland|germany|france|spain|"
    r"portugal|italy|netherlands|belgium|switzerland|austria|denmark|norway|sweden|finland|poland|"
    r"czech|romania|hungary|bulgaria|greece|serbia|croatia|ukraine|estonia|latvia|lithuania|turkey|"
    r"t[uü]rkiye|israel|egypt|nigeria|kenya|south africa|saudi arabia|united arab emirates|uae|"
    r"qatar|india|pakistan|bangladesh|sri lanka|nepal|china|hong kong|taiwan|japan|korea|singapore|"
    r"malaysia|indonesia|thailand|vietnam|philippines|australia|new zealand|(?<!new )mexico|"
    r"costa rica|guatemala|panama|colombia|argentina|chile|peru|brazil|uruguay|emea|apac|latam|"
    r"europe)\b|(?-i:\bU\.?K\b)",
    re.I,
)
PROVINCES = re.compile(
    r"\b(ontario|british columbia|quebec|québec|alberta|manitoba|saskatchewan|nova scotia)\b|"
    r"(?-i:,\s*(ON|BC|QC|AB|MB|SK|NS)\b)",
    re.I,
)
# Cities outside the US, with the country code that could be misread as a US state.
FOREIGN_CITIES = {
    "toronto": "CA", "vancouver": "CA", "montreal": "CA", "ottawa": "CA", "calgary": "CA",
    "bangalore": "IN", "bengaluru": "IN", "hyderabad": "IN", "mumbai": "IN", "pune": "IN",
    "chennai": "IN", "gurgaon": "IN", "gurugram": "IN", "noida": "IN", "new delhi": "IN",
    "berlin": "DE", "munich": "DE", "hamburg": "DE", "tel aviv": "IL", "bogota": "CO",
    "london": "", "dublin": "", "paris": "", "amsterdam": "", "edinburgh": "", "manchester": "",
    "cambridge, uk": "", "madrid": "", "barcelona": "", "lisbon": "", "warsaw": "", "krakow": "",
    "prague": "", "budapest": "", "bucharest": "", "stockholm": "", "copenhagen": "", "oslo": "",
    "helsinki": "", "zurich": "", "geneva": "", "milan": "", "athens": "", "istanbul": "",
    "dubai": "", "tokyo": "", "osaka": "", "seoul": "", "beijing": "", "shanghai": "",
    "shenzhen": "", "taipei": "", "sydney": "", "melbourne": "", "manila": "", "jakarta": "",
    "sao paulo": "", "são paulo": "", "buenos aires": "", "mexico city": "", "guadalajara": "",
}  # fmt: skip


def _has(word, text):
    return re.search(rf"(?<!\w){re.escape(word)}(?!\w)", text, re.I)


def read(text):
    """(country, states): country is "us", "abroad" or None when the text doesn't say."""
    codes = set(re.findall(rf"(?<![\w.])({ANY_CODE})(?![\w])", text))
    names = {STATE_CODES[m.lower()] for m in NAME.findall(text)}
    if text.strip() == "LA":  # the city, not Louisiana
        return "us", {"CA"}
    abroad = [c for c in FOREIGN_CITIES if _has(c, text)]
    misread = {FOREIGN_CITIES[c] for c in abroad}
    if US.search(text):
        return "us", codes | names
    if PROVINCES.search(text):
        return "abroad", set()
    if abroad and codes <= misread and not names:
        return "abroad", set()
    if COUNTRIES.search(text) and not (codes - {"CA", "IN", "DE", "IL", "CO"}) and not names:
        return "abroad", set()
    states = codes | names
    if not states:
        for city, where in CITY_STATES.items():
            if _has(city, text):
                return "us", set(where.split())
    return ("us", states) if states else (None, set())


def _wanted(text, states, places):
    if states & set(places["states"]):
        return True
    for city in places["cities"]:
        name, _, code = (x.strip() for x in city.partition(","))
        codes = {code.upper()} if code else set(CITY_STATES.get(name.lower(), "").split())
        if _has(name, text) and (not states or not codes or states & codes):
            return True
    return places["big_us_cities"] and any(
        _has(c, text) and (not states or states & set(w.split())) for c, w in BIG_CITIES.items()
    )


def judge(locations, title, places):
    """(True | False | None, note). None means the text doesn't settle it."""
    parts = [
        p.strip()
        for text in locations
        for p in re.split(r"[;|•\n]|\s/\s|\s+or\s+", text or "")
        if p.strip()
    ]
    found = [(p, *read(p)) for p in parts]
    in_us = any(country == "us" for _, country, _ in found)
    abroad = any(country == "abroad" for _, country, _ in found)
    title_abroad = read(title)[0] == "abroad"
    if title_abroad and not in_us:
        return False, ""
    if not parts:
        return True, "location not stated"
    unclear, note = False, ""
    for text, country, states in found:
        if country == "abroad" or any(
            _has(x, text) or x.upper() in states or STATE_CODES.get(x.lower()) in states
            for x in places["exclude"]
        ):
            continue
        if re.search(r"\bremote\b", text, re.I):
            if places["remote_us"]:
                if country == "us" or not abroad or in_us:
                    return True, ""
                unclear = True  # a company abroad that just says "Remote"
                continue
            if not states:
                continue
        if places["anywhere_us"] and country == "us":
            return True, ""
        if _wanted(text, states, places):
            return True, ""
        if SEVERAL.search(text):
            note = "several locations, not listed"
        elif country == "us" and not states:
            note = "US, place not stated"
        elif country is None:
            unclear = True
    if note:
        return True, note
    return (None, "") if unclear else (False, "")
