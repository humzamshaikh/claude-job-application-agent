#!/usr/bin/env python3
"""Job Shortlist's one command. Run it with --help to see what it can do."""

import sys

if sys.version_info < (3, 9):  # noqa: UP036
    sys.exit(
        "Job Shortlist needs Python 3.9 or newer. Get it from https://www.python.org/downloads/"
    )

import argparse
import datetime as dt
import importlib.util
import json
import os
import pathlib
import re
import shutil
import subprocess
import time
import venv

sys.dont_write_bytecode = True
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from shortlist import (  # noqa: E402
    UserError,
    __version__,
    config,
    digest,
    net,
    resume,
    sources,
    state,
)

TEMPLATES = pathlib.Path(__file__).resolve().parent.parent / "templates"
PLACES = {
    "config.json": "config.json",
    "answers.md": "answers.md",
    "screen.md": "screen.md",
    "facts.md": "resume/facts.md",
    "base.md": "resume/base.md",
}
# reportlab 5 installs on Python 3.9 but refuses to run there. Macs often come with 3.9.
PDF_PACKAGES = ["reportlab>=4,<5", "python-docx>=1,<2"]


def init(home, args):
    made, kept = [], []
    for name, place in PLACES.items():
        path = home / place
        if path.exists():
            kept.append(place)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(str(TEMPLATES / name), str(path))
        made.append(place)
    for folder in ("digests", "state"):
        (home / folder).mkdir(parents=True, exist_ok=True)
    if os.name == "posix":
        home.chmod(0o700)  # answers.md holds personal details
    print(f"Folder: {home}")
    print(f"Created: {', '.join(made) or 'nothing new'}")
    if kept:
        print(f"Already there, left alone: {', '.join(kept)}")


def _venv_python(home):
    parts = ("Scripts", "python.exe") if os.name == "nt" else ("bin", "python")
    return home.joinpath(".venv", *parts)


# What render actually loads. PIL has compiled parts that fail on the wrong processor type.
PDF_IMPORTS = ("reportlab.platypus", "PIL.Image", "docx")


def _can_render(python=None):
    """True when this Python (default: the running one) can load the PDF and Word tools."""
    if python is None:
        try:
            for name in PDF_IMPORTS:
                importlib.import_module(name)
        except ImportError:
            return False
        return True
    test = [str(python), "-c", f"import {', '.join(PDF_IMPORTS)}"]
    try:
        return subprocess.run(test, stderr=subprocess.DEVNULL).returncode == 0
    except OSError:
        return False


def install_pdf(home, args):
    python = _venv_python(home)
    if not _can_render(python):  # missing, or built for another Python or processor
        try:
            venv.create(str(home / ".venv"), with_pip=True, clear=True)
        except (OSError, subprocess.CalledProcessError) as e:
            raise UserError(
                f"Could not create a Python environment in {home / '.venv'}: {e}\n"
                "On Debian or Ubuntu, install python3-venv first."
            ) from None
    done = subprocess.run([str(python), "-m", "pip", "install", "--quiet", *PDF_PACKAGES])
    if done.returncode or not _can_render(python):
        raise UserError("Installing the PDF tools failed. The message above says why.")
    print("PDF and Word support is installed.")


def doctor(home, args):
    bad = 0

    def line(ok, text):
        nonlocal bad
        bad += ok is False
        print({True: "OK    ", False: "FIX   ", None: "NOTE  "}[ok] + text)

    line(True, f"Python {sys.version.split()[0]}")
    try:
        cfg = config.load(home)
        line(True, "config.json is valid")
    except UserError as e:
        line(False, str(e))
        cfg = None
    facts = home / "resume" / "facts.md"
    try:
        found = resume.Facts(facts.read_text(encoding="utf-8-sig"))
        line(True, f"facts.md has {len(found.bullets)} facts and {len(found.skills)} skills")
    except FileNotFoundError:
        line(False, "resume/facts.md is missing. The setup skill writes it.")
    except UserError as e:
        line(False, str(e))
    for name in ("config.json", "answers.md", "resume/facts.md", "resume/base.md"):
        path = home / name
        if path.exists() and "REPLACE" in path.read_text(encoding="utf-8-sig"):
            line(False, f"{name} still has REPLACE in it from the template")
    try:
        line(True, f"tracker has {len(state.read_tracker(home))} applications")
    except UserError as e:
        line(False, str(e))
    python = _venv_python(home)
    if _can_render() or _can_render(python):
        line(True, "PDF and Word support works")
    elif python.exists():
        line(False, "PDF and Word support is installed but doesn't load. Run install-pdf")
    else:
        line(None, "PDF and Word support is not installed. Run install-pdf")
    unread = _check_sources(cfg, line) if cfg and not args.offline else 0
    print("\nEverything works." if not bad + unread else f"\n{bad} to fix.")
    if unread:
        print(
            f"{unread} sources could not be read just now. The digest carries on without them. "
            "If one keeps failing, report it on the plugin's GitHub page."
        )
    return 1 if bad else 0


def _check_sources(cfg, line):
    """Print each source. Returns how many failed: not the person's to fix, so not a FIX line."""
    checks, failed = [], 0
    if cfg["sources"]["lists"]:
        checks += [
            (s["name"], lambda s=s: sources.read_list(s, net.fetch, time.time()))
            for s in sources.LISTS
        ]
    if cfg["sources"]["hacker_news"]:
        checks.append(("Hacker News", lambda: sources.read_hacker_news(["engineer"], net.fetch)))
    for w in cfg["watch"]:
        checks.append(
            (
                f"{w['company']} ({w['board']})",
                lambda w=w: sources.read_board(
                    w["company"], w["board"], w["token"], "", net.fetch, lambda title: False
                ),
            )
        )
    for (name, _), found, error in net.each(lambda c: c[1](), checks):
        if error:
            failed += 1
            line(None, f"{name}: {error}")
        elif found:
            line(True, f"{name}: {len(found)} jobs")
        else:
            line(None, f"{name}: it opened, but has no jobs in it")
    return failed


def gather(home, args):
    cfg = config.load(home)
    extra = _read_json(args.extra) if args.extra else []
    extra = extra.get("jobs", []) if isinstance(extra, dict) else extra
    print("Reading the job sources. This can take a few minutes.", file=sys.stderr, flush=True)
    summary, jobs = digest.build(home, cfg, time.time(), dt.date.today(), args.days, extra)
    print(digest.describe(summary, jobs, args.max))


def _read_json(name):
    try:
        text = (
            sys.stdin.read() if name == "-" else pathlib.Path(name).read_text(encoding="utf-8-sig")
        )
        return json.loads(text)
    except FileNotFoundError:
        raise UserError(f"There is no file {name}.") from None
    except ValueError as e:
        raise UserError(f"{name} is not valid JSON: {e}") from None


def show(home, args):
    print(digest.show(home, args.ids))


def why(home, args):
    print(digest.why(home, args.company))


def verdict(home, args):
    screen = config.fingerprint(config.screen_text(home))
    if args.verdict != "ok" and not args.reason:
        raise UserError("Add a short reason, in quotes.")
    state.save_verdict(home, screen, args.company, args.verdict, args.reason, dt.date.today())
    print(f"Saved: {args.company} is {args.verdict}")


def save_digest(home, args):
    print(digest.save(home, config.load(home), _read_json(args.file), dt.date.today()))


def watch(home, args):
    cfg = config.load(home)
    found = sources.board_from_link(args.link)
    if not found:
        raise UserError(
            "That link isn't a Greenhouse, Lever, Ashby or Workday board. Open the "
            "company's careers page, click any job, and use that job's link."
        )
    board, token = found
    if any((w["board"], w["token"].lower()) == (board, token.lower()) for w in cfg["watch"]):
        raise UserError(f"{args.company} is already watched.")
    try:
        jobs = sources.read_board(args.company, board, token, "", net.fetch, lambda title: False)
    except Exception as e:
        raise UserError(
            f"Found a {board} board called {token}, but couldn't read it: {e}"
        ) from None
    data = json.loads((home / "config.json").read_text(encoding="utf-8-sig"))
    entry = {"company": args.company, "board": board, "token": token}
    if args.note:
        entry["note"] = args.note
    data.setdefault("watch", []).append(entry)
    state.write(home / "config.json", json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    first = f" The first is: {jobs[0]['title']}" if jobs else ""
    count = f"{len(jobs)} of {jobs.total}" if getattr(jobs, "total", 0) else len(jobs)
    print(f"Watching {args.company} ({board}, {count} open jobs).{first}")


def _folder(text):
    return re.sub(r"[^\w.-]+", "-", text).strip("-.")[:60] or "unnamed"


def pick(home, args):
    date, jobs = state.pick(home, args.numbers, args.date)
    print(f"From the digest for {date}:")
    for j in jobs:
        folder = home / "resume" / _folder(j["company"]) / f"{_folder(j['title'])}.md"
        where = "; ".join(j["locations"])
        print(f"\n=== {j['n']}. {j['company']} | {j['title']} | {j['kind']} | {where}")
        print(f"Link: {j['url'] or 'none saved'}")
        print(f"Save the resume as: {folder}")
        for note in j["unsure"] + j["notes"]:
            print(f"Note: {note}")
        print("Read the live page first. This saved copy may be out of date.")
        print(f"Saved posting:\n{j['text'] or 'Not saved. Open the link.'}")


def _check(home, file):
    facts = home / "resume" / "facts.md"
    for path in (facts, file):
        if not path.exists():
            raise UserError(f"There is no file {path}.")
    text = file.read_text(encoding="utf-8-sig")
    problems, changes = resume.check(text, facts.read_text(encoding="utf-8-sig"))
    return text, problems, changes


def check_resume(home, args):
    _, problems, changes = _check(home, args.file)
    if problems:
        print(f"NOT OK. {len(problems)} to fix:")
        print("\n".join(f"- {p}" for p in problems))
        return 1
    print("OK. Every line traces back to facts.md.")
    if changes:
        print("\nReworded lines, for the person to read:")
        for before, after in changes:
            print(f"- fact:   {before}\n  resume: {after}")
    return 0


def render(home, args):
    if not _can_render():
        python = _venv_python(home)
        if not python.exists() or os.environ.get("JOB_SHORTLIST_IN_VENV"):
            raise UserError("PDF support is not working. Run install-pdf first.")
        if not _can_render(python):
            install_pdf(home, args)
        env = dict(os.environ, JOB_SHORTLIST_IN_VENV="1")
        command = [str(python), __file__, "--home", str(home), "render", str(args.file)]
        return subprocess.run(command, env=env).returncode
    text, problems, _ = _check(home, args.file)
    if problems:
        raise UserError("This resume has not passed check-resume, so it was not rendered.")
    person = next(line for kind, line in resume.blocks(text) if kind == "name")
    pdf, word = args.file.with_suffix(".pdf"), args.file.with_suffix(".docx")
    pages = resume.to_pdf(text, pdf, person)
    if pages != 1:
        pdf.unlink()
        raise UserError(f"The resume is {pages} pages even at the smallest size. Cut some lines.")
    resume.to_word(text, word, person)
    print(f"Wrote {pdf}\nWrote {word}")
    return 0


def log(home, args):
    if args.number:
        _, (j,) = state.pick(home, [args.number], args.date)
        row = {"company": j["company"], "role": j["title"], "type": j["kind"], "link": j["url"]}
        row.update(location="; ".join(j["locations"][:3]), source=j["source"])
    elif args.company and args.role:
        row = {"company": args.company, "role": args.role, "link": args.link}
        row.update(type=args.type, location=args.location, source=args.source or "Other")
    else:
        raise UserError("Give a digest number, or both --company and --role.")
    row.update(
        date_applied=dt.date.today().isoformat(),
        status="Applied",
        resume=args.resume,
        notes=args.notes,
    )
    state.log(home, row)
    print(f"Logged: {row['company']}, {row['role']}")


def status(home, args):
    row = state.set_status(home, args.company, args.status, args.role, args.next, args.next_date)
    print(f"{row['company']}, {row['role']}: {args.status}")


def parser():
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument("--home", default=argparse.SUPPRESS, help="the person's folder")
    top = argparse.ArgumentParser(description=__doc__, parents=[shared])
    top.add_argument("--version", action="version", version=__version__)
    commands = top.add_subparsers(dest="command", required=True, metavar="command")

    def add(name, function, about):
        p = commands.add_parser(name, help=about, description=about, parents=[shared])
        p.set_defaults(run=function)
        return p

    add("init", init, "create the folder from templates, never overwriting a file")
    p = add("doctor", doctor, "check Python, the settings, every source and PDF support")
    p.add_argument("--offline", action="store_true", help="skip the sources")
    add("install-pdf", install_pdf, "install PDF and Word support inside the folder")
    p = add("gather", gather, "collect and filter postings, and print the short list")
    p.add_argument("--days", type=int, help="how far back to look (default: window_days)")
    p.add_argument("--extra", help="a JSON file of jobs found by hand, to filter the same way")
    p.add_argument("--max", type=int, default=80, help="how many to print (default 80)")
    p = add("show", show, "print the saved text of gathered jobs")
    p.add_argument("ids", nargs="+")
    p = add("why", why, "say what the last run did with a company's jobs")
    p.add_argument("company")
    p = add("verdict", verdict, "save a company decision")
    p.add_argument("company")
    p.add_argument("verdict", choices=("ok", "note", "exclude"))
    p.add_argument("reason", nargs="?", default="")
    p = add("save-digest", save_digest, "number the ranked jobs and save the digest")
    p.add_argument("file", help="a JSON file, or - to read it from standard input")
    p = add("watch", watch, "always check one company's board, from a link to any of its jobs")
    p.add_argument("company")
    p.add_argument("link")
    p.add_argument("--note", help="something to show with its jobs")
    p = add("pick", pick, "print saved jobs by their digest numbers")
    p.add_argument("numbers", nargs="+", type=int)
    p.add_argument("--date", help="an older digest, such as 2027-01-05")
    p = add("check-resume", check_resume, "fail if a resume has something facts.md doesn't")
    p.add_argument("file", type=pathlib.Path)
    p = add("render", render, "turn a checked resume into a one-page PDF and a Word file")
    p.add_argument("file", type=pathlib.Path)
    p = add("log", log, "add a submitted application to the tracker")
    p.add_argument("number", nargs="?", type=int, help="its number in the digest")
    for name in (
        "date",
        "company",
        "role",
        "link",
        "type",
        "location",
        "source",
        "resume",
        "notes",
    ):
        p.add_argument(f"--{name}")
    p = add("status", status, "update an application in the tracker")
    p.add_argument("company")
    p.add_argument("status", choices=state.STATUSES)
    p.add_argument("--role", help="part of the title, when a company has several")
    p.add_argument("--next", help="the next step")
    p.add_argument("--next-date", help="when it is due")
    return top


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = parser().parse_args(argv)
    home = getattr(args, "home", None) or os.environ.get("JOB_SEARCH_HOME") or "~/job-search"
    try:
        return args.run(pathlib.Path(home).expanduser().resolve(), args) or 0
    except UserError as e:
        print(f"Problem: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
