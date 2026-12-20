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
    if args.format == "json":
        json.dump(result.to_dict(), sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        sys.stdout.write(to_markdown(result, limit=args.limit))
    return 0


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
