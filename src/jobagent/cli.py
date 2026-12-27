"""jobagent: fetch and rank new postings, track applications, and manage your profile."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from jobagent import __version__
from jobagent.config import load_config
from jobagent.digest import run_digest, to_markdown
from jobagent.fetchers._util import from_iso
from jobagent.profile import (
    learn_answer,
    parse_resume,
    render_profile,
    run_interview,
    run_search_interview,
    write_search_config,
)
from jobagent.tracker import find_follow_ups, mark_followed_up, open_tracker
from jobagent.weekly import to_markdown as weekly_markdown
from jobagent.weekly import weekly_summary


def _today(cfg_tz: str, override: str | None) -> date:
    return date.fromisoformat(override) if override else datetime.now(ZoneInfo(cfg_tz)).date()


def cmd_digest(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    if args.tracker:
        cfg.tracker.backend, cfg.tracker.path = "csv", args.tracker
    since = from_iso(args.since) if args.since else None
    result = run_digest(cfg, datetime.now(UTC), since=since, simplify_file=args.simplify_file)
    if args.ai:
        from jobagent.ai import AIError, get_provider
        from jobagent.ai.rank import ai_rank

        try:
            result.jobs = ai_rank(
                result.jobs,
                _read_optional(args.background),
                cfg.candidate,
                get_provider(cfg.ai),
                top=cfg.ai.rank_top,
            )
        except AIError as exc:
            result.errors.append(f"AI ranking skipped: {exc}")
    if args.format == "json":
        json.dump(result.to_dict(), sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        sys.stdout.write(to_markdown(result, limit=args.limit))
    return 0


def _read_optional(path: str | None) -> str:
    if not path:
        return ""
    p = Path(path).expanduser()
    return p.read_text(encoding="utf-8") if p.exists() else ""


def cmd_tailor(args: argparse.Namespace) -> int:
    from jobagent.ai import AIError, get_provider
    from jobagent.ai.tailor import kit_markdown, read_posting, resume_html, slug, tailor

    cfg = load_config(args.config)
    questions = list(args.question or [])
    if args.questions_file:
        questions += [
            q.strip(" -\t")
            for q in Path(args.questions_file).read_text(encoding="utf-8").splitlines()
            if q.strip()
        ]
    try:
        provider = get_provider(cfg.ai)
        posting = read_posting(args.job)
        kit = tailor(
            Path(args.resume).expanduser().read_text(encoding="utf-8"),
            posting,
            provider,
            company=args.company,
            role=args.role,
            background=_read_optional(args.background),
            questions=questions or None,
        )
    except AIError as exc:
        print(f"Couldn't tailor: {exc}", file=sys.stderr)
        return 1
    out = Path(args.out or f"output/{slug(args.company or 'job')}")
    out.mkdir(parents=True, exist_ok=True)
    title = " - ".join(p for p in (args.company, args.role) if p) or "Resume"
    (out / "resume.md").write_text(kit.resume + "\n", encoding="utf-8")
    (out / "resume.html").write_text(resume_html(kit.resume, title), encoding="utf-8")
    (out / "kit.md").write_text(
        kit_markdown(kit, args.company, args.role, _read_optional(args.profile)), encoding="utf-8"
    )
    print(f"Wrote {out}/resume.md, resume.html (open it and Print > Save as PDF) and kit.md")
    print(f"Model: {provider.name} {provider.model}")
    if kit.needs_review:
        print("Check before using: the resume has words or numbers your original didn't.")
        if kit.check_terms:
            print(f"  words from the posting: {', '.join(kit.check_terms)}")
        if kit.check_numbers:
            print(f"  new numbers: {', '.join(kit.check_numbers)}")
    return 0


def cmd_ai_check(args: argparse.Namespace) -> int:
    from jobagent.ai import AIError, get_provider

    cfg = load_config(args.config)
    try:
        provider = get_provider(cfg.ai)
        reply = provider.complete("Reply with one word.", "Say ready.")
    except AIError as exc:
        print(f"Not working yet: {exc}", file=sys.stderr)
        return 1
    print(f"{provider.name} ({provider.model}) answered: {reply.strip()[:80]}")
    return 0


def cmd_watch_add(args: argparse.Namespace) -> int:
    from jobagent.watch import add_to_config, find_boards

    lookup = find_boards(args.company_or_link)
    if not lookup.boards:
        print(lookup.message)
        return 1
    if len(lookup.boards) > 1 and not args.pick:
        print(
            f"Found {len(lookup.boards)} possible boards. Re-run with --pick N for the right one:"
        )
        for i, b in enumerate(lookup.boards, 1):
            print(f"  {i}. {b.ats}:{b.token}: {b.open_roles} open, e.g. {b.sample or 'none open'}")
        return 2
    board = lookup.boards[(args.pick or 1) - 1]
    name = args.name or (
        args.company_or_link if "/" not in args.company_or_link else board.token.split("/")[0]
    )
    print(f"{board.ats}:{board.token}: {board.open_roles} open roles.")
    if board.sample:
        print(f"  For example: {board.sample}")
        print("  If that isn't the right company, remove the block from jobagent.toml.")
    if args.dry_run:
        return 0
    if not Path(args.config).exists():
        print(f"{args.config} doesn't exist yet. Run 'jobagent init' first.")
        return 1
    if add_to_config(board.entry(name), args.config):
        print(f"Watching {name}. Added to {args.config}.")
    else:
        print(f"{name} is already in {args.config}.")
    return 0


def cmd_watch_list(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    if not cfg.watchlist:
        print('No companies watched yet. Add one with: jobagent watch add "Company"')
    for entry in cfg.watchlist:
        print(f"{entry.company}: {entry.ats}:{entry.token}")
    return 0


def cmd_watch_run(args: argparse.Namespace) -> int:
    from jobagent.watch import load_seen, run_watch, save_seen
    from jobagent.watch import to_markdown as watch_markdown

    cfg = load_config(args.config)
    entries = cfg.watchlist
    if args.company:
        wanted = {c.lower() for c in args.company}
        entries = [e for e in entries if e.company.lower() in wanted]
    if not entries:
        print('No matching companies to watch. Add one with: jobagent watch add "Company"')
        return 1
    seen = load_seen(cfg.watch.seen_file)
    today = _today(cfg.timing.timezone, args.today)
    rows = open_tracker(cfg.tracker, args.tracker).rows()
    result = run_watch(cfg, seen, rows, today, entries=entries)
    if not args.dry_run:
        save_seen(seen if seen is not None else _all_seen(result, today), cfg.watch.seen_file)
    if args.baseline:
        print(f"Marked everything open now as seen ({len(result.fits) + len(result.other_new)}).")
        return 0
    if args.format == "json":
        json.dump(result.to_dict(), sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        sys.stdout.write(watch_markdown(result, today))
    return 0


def _all_seen(result, today: date) -> dict[str, str]:
    from jobagent.watch import seen_key

    return {seen_key(j): today.isoformat() for j in result.fits + result.other_new}


def cmd_followups(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    tracker = open_tracker(cfg.tracker, args.tracker)
    items = find_follow_ups(tracker.rows(), _today(cfg.timing.timezone, args.today), cfg.tracker)
    items = items[: args.limit]
    if args.format == "json":
        json.dump([f.to_dict() for f in items], sys.stdout, indent=2)
        sys.stdout.write("\n")
    elif not items:
        print("No follow-ups due.")
    else:
        for i, f in enumerate(items, 1):
            print(f"F{i}. {f.company}: {f.role} ({f.days_since_applied} days, {f.rule})")
    return 0


def cmd_log(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    open_tracker(cfg.tracker, args.tracker).append(
        {
            "Company": args.company,
            "Role": args.role,
            "Type": args.type,
            "Location": args.location,
            "Job Link": args.link,
            "Date Applied": args.date or _today(cfg.timing.timezone, None).isoformat(),
            "Status": "Applied",
            "Notes": args.notes,
            "Contact": args.contact,
            "Source": args.source,
        },
    )
    print(f"Logged {args.company}: {args.role}")
    return 0


def cmd_followed_up(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    tracker = open_tracker(cfg.tracker, args.tracker)
    changed = mark_followed_up(
        tracker, args.company, _today(cfg.timing.timezone, args.today), args.role
    )
    print(f"Marked {changed} row(s) followed up.")
    return 0 if changed else 1


def cmd_weekly(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    rows = open_tracker(cfg.tracker, args.tracker).rows()
    summary = weekly_summary(rows, _today(cfg.timing.timezone, args.week_ending), cfg.tracker)
    if args.format == "json":
        json.dump(summary.to_dict(), sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        sys.stdout.write(weekly_markdown(summary))
    return 0


def cmd_init(args: argparse.Namespace) -> int:
    out = Path(args.output)
    if out.exists() and not args.force:
        print(f"{out} already exists. Use --force to overwrite it.")
        return 1
    prefill = {}
    if args.resume:
        facts = parse_resume(Path(args.resume).expanduser().read_text(encoding="utf-8"))
        prefill = facts.as_defaults()
        print(
            f"Pre-filled from your resume: {', '.join(prefill) or 'nothing found'}. Check each one."
        )
    answers = run_interview(prefill=prefill)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_profile(answers), encoding="utf-8")
    print(f"\nSaved {out}. It's git-ignored, so it stays on your computer.")

    search_out = Path(args.config)
    if search_out.exists() and not args.force:
        print(f"{search_out} already exists; leaving it as is (use --force to rewrite it).")
        return 0
    search = run_search_interview(
        prefill={**prefill, "sponsorship": answers.get("sponsorship", "")}
    )
    search_out.parent.mkdir(parents=True, exist_ok=True)
    write_search_config(search, Path(args.template), search_out)
    print(f"Saved {search_out}. Edit it any time to change role types, sources or locations.")
    return 0


def cmd_learn(args: argparse.Namespace) -> int:
    result = learn_answer(args.file, args.question, args.answer)
    print(f"{result.capitalize()} answer in {args.file}.")
    return 0


def cmd_import_resume(args: argparse.Namespace) -> int:
    facts = parse_resume(Path(args.resume).expanduser().read_text(encoding="utf-8"))
    json.dump(facts.as_defaults(), sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="jobagent", description=__doc__)
    parser.add_argument("--version", action="version", version=f"jobagent {__version__}")
    parser.add_argument("--config", default="config/jobagent.toml", help="path to jobagent.toml")
    parser.add_argument("--tracker", help="override the tracker CSV path")
    sub = parser.add_subparsers(dest="command", required=True)

    d = sub.add_parser("digest", help="fetch, filter, dedupe and score new postings")
    d.add_argument("--since", help="ISO timestamp; default is since the last weekday-morning run")
    d.add_argument("--simplify-file", help="local listings.json from a SimplifyJobs clone")
    d.add_argument("--format", choices=["json", "md"], default="json")
    d.add_argument("--limit", type=int, default=25, help="max roles in Markdown output")
    d.add_argument("--ai", action="store_true", help="re-rank the top roles with your [ai] model")
    d.add_argument("--background", default="config/background.md", help="used by --ai")
    d.set_defaults(func=cmd_digest)

    f = sub.add_parser("followups", help="list applications due for a follow-up")
    f.add_argument("--today", help="YYYY-MM-DD (default: today in your timezone)")
    f.add_argument("--format", choices=["json", "md"], default="json")
    f.add_argument("--limit", type=int, default=5)
    f.set_defaults(func=cmd_followups)

    lg = sub.add_parser("log", help="append a submitted application to the tracker")
    lg.add_argument("--company", required=True)
    lg.add_argument("--role", required=True)
    lg.add_argument("--type", default="New Grad")
    lg.add_argument("--location", default="")
    lg.add_argument("--link", default="")
    lg.add_argument("--date", help="YYYY-MM-DD (default: today)")
    lg.add_argument("--notes", default="")
    lg.add_argument("--contact", default="")
    lg.add_argument("--source", default="", help="where you found it, e.g. simplify, hn, ashby")
    lg.set_defaults(func=cmd_log)

    fu = sub.add_parser("followed-up", help="record that you sent a follow-up")
    fu.add_argument("company")
    fu.add_argument("--role", help="limit to one role at that company")
    fu.add_argument("--today", help="YYYY-MM-DD (default: today)")
    fu.set_defaults(func=cmd_followed_up)

    wk = sub.add_parser("weekly", help="weekly summary: sent, replies, best sources")
    wk.add_argument("--week-ending", help="YYYY-MM-DD (default: today)")
    wk.add_argument("--format", choices=["json", "md"], default="md")
    wk.set_defaults(func=cmd_weekly)

    ini = sub.add_parser("init", help="guided profile setup (writes config/profile.md)")
    ini.add_argument("--resume", help="Markdown or text resume to pre-fill contact and education")
    ini.add_argument("--output", default="config/profile.md")
    ini.add_argument("--force", action="store_true", help="overwrite existing files")
    ini.add_argument("--template", default="config/jobagent.example.toml")
    ini.set_defaults(func=cmd_init)

    t = sub.add_parser(
        "tailor", help="tailor your resume to one posting and draft form answers (any AI)"
    )
    t.add_argument("--resume", required=True, help="your base resume in Markdown")
    t.add_argument("--job", required=True, help="posting link, or a .txt file with its text")
    t.add_argument("--company", default="")
    t.add_argument("--role", default="")
    t.add_argument("--question", action="append", help="a form question to answer (repeatable)")
    t.add_argument("--questions-file", help="one form question per line")
    t.add_argument("--background", default="config/background.md")
    t.add_argument("--profile", default="config/profile.md", help="standing answers to include")
    t.add_argument("--out", help="output folder (default output/<company>)")
    t.set_defaults(func=cmd_tailor)

    ai = sub.add_parser("ai", help="AI provider helpers")
    aisub = ai.add_subparsers(dest="ai_command", required=True)
    chk = aisub.add_parser("check", help="send a one-word test to your [ai] provider")
    chk.set_defaults(func=cmd_ai_check)

    w = sub.add_parser("watch", help="watch companies and report only their new roles that fit")
    wsub = w.add_subparsers(dest="watch_command", required=True)
    wa = wsub.add_parser("add", help="find a company's job board and add it to the watchlist")
    wa.add_argument("company_or_link", help='a company name ("Ramp") or any job link from it')
    wa.add_argument("--name", help="company name to show (default: what you typed)")
    wa.add_argument("--pick", type=int, help="which board, when more than one is found")
    wa.add_argument("--dry-run", action="store_true", help="look it up without saving")
    wa.set_defaults(func=cmd_watch_add)
    wl = wsub.add_parser("list", help="show watched companies")
    wl.set_defaults(func=cmd_watch_list)
    wr = wsub.add_parser("run", help="check watched boards; show new roles that fit")
    wr.add_argument("--company", action="append", help="only this company (repeatable)")
    wr.add_argument("--format", choices=["json", "md"], default="md")
    wr.add_argument("--today", help="YYYY-MM-DD (default: today)")
    wr.add_argument("--dry-run", action="store_true", help="don't remember what was shown")
    wr.add_argument(
        "--baseline", action="store_true", help="mark everything open now as seen, show nothing"
    )
    wr.set_defaults(func=cmd_watch_run)

    prof = sub.add_parser("profile", help="profile helpers")
    psub = prof.add_subparsers(dest="profile_command", required=True)
    learn = psub.add_parser("learn", help="save an answer to a new form question")
    learn.add_argument("--question", required=True)
    learn.add_argument("--answer", required=True)
    learn.add_argument("--file", default="config/profile.md")
    learn.set_defaults(func=cmd_learn)
    imp = psub.add_parser("import-resume", help="print contact/education found in a resume")
    imp.add_argument("resume")
    imp.set_defaults(func=cmd_import_resume)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
