"""Telling whether two postings are the same job."""

import hashlib
import re

_UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"


def job_id(url):
    """The posting's own id from its link, or the cleaned-up link when it has none."""
    url = (url or "").strip()
    m = re.search(r"[?&]gh_jid=(\d+)", url) or re.search(r"ycombinator\.com/item\?id=(\d+)", url)
    if m:
        return m.group(1)
    m = re.search(r"myworkdayjobs\.com/.*_([A-Za-z]{0,5}-?\d[\w-]*)", url)
    if m:
        # Ids such as R123 repeat between companies, so the site's name goes with it.
        return url.split("//")[-1].split(".")[0].lower() + ":" + m.group(1).lower()
    found = re.findall(rf"({_UUID}|\d{{7,}})", url.lower())
    if found:
        return found[-1]
    url = re.sub(r"^https?://(www\.)?", "", url.lower().split("#")[0])
    url = re.sub(r"[?&](utm_[^&]*|ref=[^&]*|source=[^&]*|gh_src=[^&]*)", "", url)
    return re.sub(r"(/(apply|application))?/?$", "", url)


def company_key(name):
    name = re.sub(r"\((yc|y combinator)[^)]*\)", "", (name or "").lower())
    name = re.sub(r"\b(inc|llc|corp|corporation|ltd|co)\b\.?", "", name)
    return re.sub(r"[^\w]", "", name)


def role_key(company, title):
    title = re.sub(
        r"\b(new ?grad(uate)?|entry[- ]level|early[- ]career|20[23]\d|remote|hybrid)\b",
        "",
        (title or "").lower(),
    )
    title = " ".join(re.sub(r"[^\w+#]", " ", title).split())
    title = re.sub(r"\s(i|1)$", "", title)
    return f"{company_key(company)}|{title.replace(' ', '')}"


def keys(job):
    """Everything that identifies this job. Two jobs sharing any key are the same."""
    out = {role_key(job.get("company"), job.get("title"))}
    if job.get("url"):
        out.add(job_id(job["url"]))
    return out


def short_id(job):
    text = job_id(job["url"]) if job.get("url") else role_key(job["company"], job["title"])
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:6]
