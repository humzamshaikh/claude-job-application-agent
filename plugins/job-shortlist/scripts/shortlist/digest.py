"""The short list for the digest run to judge, and the numbered digest it saves."""

import collections
import json
import re

from . import UserError, config, filters, identity, net, sources, state

SECTIONS = ("full-time", "part-time", "internship")
TEXT_KEPT = 12_000


def settings_print(home, cfg):
    """Changes whenever a setting that decides what fits changes."""
    skip = ("watch", "limits", "tracker", "window_days", "sources")
    return config.fingerprint({k: v for k, v in cfg.items() if k not in skip})


def build(home, cfg, now, today, days=None, extra=(), fetch=net.fetch, each=net.each):
    """Gather, filter and deduplicate. Saves and returns the candidates with a summary."""
    since = now - (days or cfg["window_days"]) * 86400
    pool, problems, counts = sources.gather(cfg, fetch, each, now)
    for x in extra:
        if not isinstance(x, dict) or not x.get("company") or not x.get("title"):
            raise UserError("Each job in the extra file needs at least a company and a title.")
        where = x.get("locations") or []
        pool.append(
            sources.job(
                str(x.get("source") or "Other"),
                x["company"],
                x["title"],
                x.get("url"),
                [where] if isinstance(where, str) else where,
                now,
                x.get("text") or "",
                pay=x.get("pay") or "",
            )
        )
    recent = [j for j in pool if filters.is_recent(j, since)]
    undated = [j for j in pool if j.get("watched") and not j.get("posted")]
    recent += undated  # a watched company's job is worth showing even with no date

    settings = settings_print(home, cfg)
    seen = state.seen_keys(home, settings, today)
    applied = set()
    for row in state.read_tracker(home):
        applied |= identity.keys(
            {"company": row["company"], "title": row["role"], "url": row["link"]}
        )
    screen = config.fingerprint(config.screen_text(home))
    screening = bool(config.screen_text(home))
    verdicts = state.verdicts(home, screen) if screening else {}

    filtered, already, before = [], set(), set()
    todo = []
    for j in recent:
        ids = identity.keys(j)
        if ids & applied:
            already.add(j["company"])
        elif ids & seen:
            before |= {min(ids)}
        else:
            todo.append(j)

    def passes(j):
        result = filters.check(j, cfg)
        verdict = verdicts.get(identity.company_key(j["company"]))
        if not result.failed and verdict and verdict["verdict"] == "exclude":
            result.fail("company screen", verdict["reason"])
        if result.failed:
            filtered.append(
                {
                    "company": j["company"],
                    "title": j["title"],
                    "url": j["url"],
                    "failed": result.failed,
                    "line": result.line,
                }
            )
            return False
        j["unsure"], j["notes"] = result.unsure, result.notes
        if verdict and verdict["verdict"] == "note":
            j["notes"].append("company: " + verdict["reason"])
        if j.get("watch_note"):
            j["notes"].append("watched: " + j["watch_note"])
        return True

    todo = [j for j in todo if passes(j)]
    # Copies with the full text come first, so a duplicate never hides the better one.
    todo.sort(key=lambda j: (not j.get("watched"), not j["text"]))
    kept, have = [], set()
    for j in todo:
        ids = identity.keys(j)
        if not ids & have:
            kept.append(j)
        have |= ids
    bare = [j for j in kept if not j["text"]]
    unopened = sources.add_text(bare, pool, fetch, each)
    if unopened:
        problems.append(
            f"{unopened} postings could not be opened, so their requirements are unknown"
        )
    gained = {id(j) for j in bare if j["text"]}
    kept = [j for j in kept if id(j) not in gained or passes(j)]

    for j in kept:
        j["id"] = identity.short_id(j)
        j["have"] = filters.skills_in(j["text"], cfg["skills"]["have"])
        j["weak"] = filters.skills_in(j["text"], cfg["skills"]["weak"])
        j["pay"] = filters.pay_in(j["text"]) or j.get("pay", "")
        j["text"] = j["text"][:TEXT_KEPT]
    kept.sort(
        key=lambda j: (
            SECTIONS.index(j["kind"]),
            not j.get("watched"),
            len(j["weak"]) - len(j["have"]),
            -(j["posted"] or 0),
            j["company"].lower(),
        )
    )
    names = sorted({j["company"] for j in kept}, key=str.lower)
    reasons = collections.Counter(f["failed"] for f in filtered)
    summary = {
        "date": today.isoformat(),
        "settings": settings,
        "recent": len(recent),
        "days": days or cfg["window_days"],
        "kept": len(kept),
        "filtered": dict(reasons.most_common()),
        "already_applied": sorted(already),
        "shown_before": len(before),
        "not_read": sum(not j["text"] for j in kept),
        "problems": problems,
        "sources_read": counts["sources_read"],
        "to_screen": [n for n in names if screening and identity.company_key(n) not in verdicts],
    }
    if not counts["sources_read"]:
        raise UserError(
            "No source could be read, so there is no list today:\n"
            + "\n".join(f"- {p}" for p in problems)
        )
    fields = ("id", "company", "title", "url", "locations", "kind", "source", "pay")
    fields += ("have", "weak", "unsure", "notes", "text")
    jobs = [{k: j[k] for k in fields} for j in kept]
    state.save(home, "candidates.json", {"summary": summary, "jobs": jobs})
    state.save(home, "filtered.json", filtered)
    looked = {
        "found": sorted({identity.company_key(j["company"]) for j in pool}),
        "failed": sorted({identity.company_key(c) for c in counts["boards_failed"]}),
    }
    state.save(home, "companies_read.json", looked)
    return summary, jobs


def _where(job):
    places = job["locations"]
    more = f" +{len(places) - 3}" if len(places) > 3 else ""
    return "; ".join(places[:3]) + more or "not stated"


def describe(summary, jobs, most):
    """What `gather` prints for the digest run."""
    lines = [
        f"{summary['recent']} postings from the last {summary['days']} days. "
        f"{summary['kept']} kept, {sum(bool(j['unsure']) for j in jobs)} of them UNSURE, "
        f"{summary['not_read']} with requirements not read.",
        "Filtered out: "
        + (", ".join(f"{k} {n}" for k, n in summary["filtered"].items()) or "none"),
        f"Shown before: {summary['shown_before']}. "
        f"Already applied: {', '.join(summary['already_applied']) or 'none'}",
    ]
    lines += [f"NOT READ: {p}" for p in summary["problems"]]
    if summary["to_screen"]:
        lines.append(f"COMPANIES TO SCREEN: {'; '.join(summary['to_screen'])}")
    shown = jobs if most is None else _share(jobs, most)
    section = None
    for j in shown:
        if j["kind"] != section:
            section = j["kind"]
            lines += ["", f"## {section}"]
        lines.append(
            f"[{j['id']}] {j['company']} | {j['title']} | {_where(j)}"
            f" | {j['pay'] or 'pay not stated'} | have: {', '.join(j['have']) or '-'}"
            f" | weak: {', '.join(j['weak']) or '-'}"
            f" | {j['source']} | {j['url'] or 'no link'}"
        )
        lines += [f"    UNSURE {u}" for u in j["unsure"]]
        lines += [f"    note: {n}" for n in j["notes"]]
    if len(shown) < len(jobs):
        lines += [
            "",
            f"{len(jobs) - len(shown)} more kept jobs are not printed. "
            "They stay for the next run. Use --max to see more.",
        ]
    return "\n".join(lines)


def _share(jobs, most):
    """The first jobs of each section, so a long section can't push out the others."""
    groups = [[j for j in jobs if j["kind"] == s] for s in SECTIONS]
    take, left = [0] * len(groups), most
    while left and any(t < len(g) for t, g in zip(take, groups)):
        for n, group in enumerate(groups):
            if left and take[n] < len(group):
                take[n] += 1
                left -= 1
    return [j for n, group in enumerate(groups) for j in group[: take[n]]]


def why(home, company):
    """What the last run did with one company's jobs."""
    want = identity.company_key(company)
    last = state.load(home, "candidates.json", None)
    if not last or not want:
        raise UserError("Nothing has been gathered yet. Run gather first.")

    def match(name):
        return identity.company_key(name).startswith(want)

    kept = [j for j in last["jobs"] if match(j["company"])]
    out = [f"KEPT: {j['company']} | {j['title']} | {_where(j)}" for j in kept]
    for r in state.load(home, "filtered.json", []):
        if match(r["company"]):
            line = f' | "{r["line"]}"' if r["line"] else ""
            out.append(f"FILTERED OUT: {r['company']} | {r['title']} | {r['failed']}{line}")
    looked = state.load(home, "companies_read.json", {"found": [], "failed": []})
    if any(match(c) for c in looked["failed"]):
        out.append(f"{company}'s own job board couldn't be read, so some jobs may be missing.")
    elif not out and any(match(c) for c in looked["found"]):
        out.append(
            f"{company} has postings, but none that are new: they are older than "
            f"{last['summary']['days']} days, already shown, or already applied to."
        )
    elif not out:
        out.append(
            f"No source that was read had a job from {company}. To check its own board every "
            "time, use watch with a link to any of its jobs."
        )
    return "\n".join(out[:40])


def show(home, ids):
    jobs = {j["id"]: j for j in state.load(home, "candidates.json", {"jobs": []})["jobs"]}
    missing = [i for i in ids if i not in jobs]
    if missing:
        raise UserError(f"Not in the last gathered list: {', '.join(missing)}")
    return "\n\n".join(
        f"=== [{i}] {jobs[i]['company']} | {jobs[i]['title']} | {jobs[i]['url']}\n"
        + (jobs[i]["text"] or "No text saved. Open the link.")
        for i in ids
    )


def save(home, cfg, ranked, today):
    """Number the ranked jobs, write the digest files, then mark the jobs as shown."""
    last = state.load(home, "candidates.json", None)
    if not last:
        raise UserError("Nothing has been gathered yet. Run gather first.")
    if last["summary"].get("saved"):
        raise UserError("This list was already saved as a digest. Run gather again first.")
    known = {j["id"]: j for j in last["jobs"]}
    if not isinstance(ranked, dict) or not isinstance(ranked.get("jobs"), list):
        raise UserError('The ranked file should look like {"jobs": [{"id": ...}], "dropped": []}.')
    chosen, dropped = ranked["jobs"], ranked.get("dropped") or []
    ids = [x.get("id") if isinstance(x, dict) else None for x in chosen + dropped]
    unknown = sorted({str(i) for i in ids if i not in known})
    if unknown:
        raise UserError(f"These ids are not in the gathered list: {', '.join(unknown)}")
    twice = [i for i, n in collections.Counter(ids).items() if n > 1]
    if twice:
        raise UserError(f"These ids appear more than once: {', '.join(twice)}")
    if any(not str(x.get("reason") or "").strip() for x in dropped):
        raise UserError("Every dropped job needs a reason.")

    path = home / "digests" / f"{today.isoformat()}.json"
    saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"jobs": []}
    earlier = len(saved["jobs"])  # a second digest on one day carries on counting
    fresh, number = [], earlier
    for over in (False, True):
        for section in SECTIONS:
            group = [x for x in chosen if known[x["id"]]["kind"] == section]
            limit = cfg["limits"][section]
            for x in group[limit:] if over else group[:limit]:
                number += 1
                extra = {k: " ".join(str(x.get(k) or "").split()) for k in ("why", "catch")}
                fresh.append(dict(known[x["id"]], n=number, over_limit=over, **extra))
    rest = [known[i] for i in known if i not in ids]
    summary = dict(last["summary"], read_and_dropped=len(dropped), not_checked=len(rest))
    text = markdown(summary, fresh, rest, today)
    old = path.with_suffix(".md")
    if earlier and old.exists():
        text = old.read_text(encoding="utf-8") + "\n" + text
    day = {"date": today.isoformat(), "jobs": saved["jobs"] + fresh}
    state.write(old, text)
    state.write(path, json.dumps(day, indent=1, ensure_ascii=False))
    state.remember(home, fresh, [known[x["id"]] for x in dropped], summary["settings"], today)
    last["summary"]["saved"] = True
    state.save(home, "candidates.json", last)
    return text


def markdown(summary, jobs, rest, today):
    filtered = ", ".join(f"{k} {n}" for k, n in summary["filtered"].items()) or "none"
    lines = [
        f"# Jobs for {today:%A, %B} {today.day}",
        "",
        f"{summary['recent']} postings from the last {summary['days']} days. "
        f"Filtered out: {filtered}. Read and dropped: {summary['read_and_dropped']}. "
        f"Requirements not read: {sum(not j['text'] for j in jobs)} of the {len(jobs)} below.",
    ]
    if summary["problems"]:
        lines += ["", "**Not read today:**", *[f"- {p}" for p in summary["problems"]]]
    section = None
    for j in (x for x in jobs if not x["over_limit"]):
        if j["kind"] != section:
            section = j["kind"]
            lines += ["", f"## {section.capitalize()}"]
        link = f"[{j['title']}]({j['url']})" if j["url"] else j["title"]
        lines += ["", f"**{j['n']}. {j['company']}**: {link}"]
        lines.append(f"   {_where(j)}. {j['pay'] or 'Pay not stated'}. Source: {j['source']}.")
        if j["why"]:
            lines.append(f"   Why: {j['why']}")
        catches = [j["catch"]] if j["catch"] else []
        unread = re.search(r"(not|n't) (be )?(read|checked)", j["catch"])
        catches += [
            n for n in j["notes"] if n not in j["catch"] and not (unread and n == filters.NOT_READ)
        ]
        if catches:
            lines.append(f"   Catch: {'; '.join(catches)}")
    if not jobs:
        lines += ["", "Nothing new that fits today."]
    over = [j for j in jobs if j["over_limit"]]
    if over:
        lines += ["", "## Over the limit", ""]
        lines += [f"{j['n']}. {j['company']}: {j['title']}  " for j in over]
    if rest:
        lines += ["", "## Not checked yet", ""]
        lines += [
            "These passed the basic filters. They come back in the next list. "
            "To check one now, ask for it by name.",
            "",
        ]
        lines += [
            f"- {j['company']}: " + (f"[{j['title']}]({j['url']})" if j["url"] else j["title"])
            for j in rest[:25]
        ]
        if len(rest) > 25:
            lines.append(f"- and {len(rest) - 25} more")
    return "\n".join(lines) + "\n"
