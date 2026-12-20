"""Tailor a resume to one posting and draft form answers, with a check for invented content.

The output is an "application kit" anyone can use, whatever AI tool they have: a tailored
resume (Markdown plus a print-ready HTML page for Save as PDF) and copy-paste answers.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from pathlib import Path

from jobagent.ai.prompts import DEFAULT_QUESTIONS, TAILOR_PROMPT, TAILOR_SYSTEM
from jobagent.ai.providers import AIError, Provider
from jobagent.fetchers._util import strip_html
from jobagent.http import USER_AGENT

POSTING_CHARS = 20000
MARKERS = ("RESUME", "CHANGES", "ANSWERS", "GAPS")
_WORD = re.compile(r"[A-Za-z][A-Za-z0-9+#]*(?:[.\-/][A-Za-z0-9+#]+)*")
_NUMBER = re.compile(r"\d[\d,.]*\s*(?:%|\+|k\b|x\b|ms\b)?", re.I)
# Sentence-start words a posting capitalizes that are never a skill claim.
COMMON = frozenset(
    [
        "about",
        "and",
        "are",
        "build",
        "for",
        "from",
        "help",
        "join",
        "our",
        "the",
        "this",
        "what",
        "who",
        "will",
        "with",
        "you",
        "your",
        "team",
        "role",
        "work",
        "experience",
    ]
)


@dataclass
class Kit:
    resume: str
    changes: str = ""
    answers: str = ""
    gaps: str = ""
    check_terms: list[str] = field(default_factory=list)
    check_numbers: list[str] = field(default_factory=list)

    @property
    def needs_review(self) -> bool:
        return bool(self.check_terms or self.check_numbers)


def read_posting(source: str) -> str:
    """Posting text from a file path or a URL (HTML is reduced to text)."""
    path = Path(source).expanduser()
    if path.exists():
        return path.read_text(encoding="utf-8")
    if not source.startswith(("http://", "https://")):
        raise AIError(f"{source} is neither a file nor a link.")
    import urllib.request

    request = urllib.request.Request(source, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read().decode("utf-8", "replace")
    except Exception as exc:
        raise AIError(f"Couldn't open {source}: {exc}") from exc
    raw = re.sub(r"<(script|style)\b.*?</\1>", " ", raw, flags=re.S | re.I)
    text = strip_html(raw)
    if len(text) < 300:
        raise AIError(
            "That page had almost no text (it may load with JavaScript). "
            "Copy the posting into a .txt file and pass the file instead."
        )
    return text


def split_reply(reply: str) -> dict[str, str]:
    parts: dict[str, str] = {}
    pattern = re.compile(r"^\s*=+\s*(" + "|".join(MARKERS) + r")\s*=+\s*$", re.M)
    matches = list(pattern.finditer(reply))
    for i, match in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(reply)
        parts[match.group(1)] = reply[match.end() : end].strip()
    if not parts.get("RESUME"):
        raise AIError("The AI reply had no === RESUME === section. Try again or another model.")
    return parts


def _words(text: str) -> set[str]:
    return {w.lower().rstrip(".") for w in _WORD.findall(text)}


def unsupported_terms(original: str, tailored: str, posting: str) -> list[str]:
    """Skill-like words (names, acronyms, tools) the tailored resume took from the posting
    that the original resume never had. Plain lowercase words are left alone."""
    have = _words(original)
    wanted = {
        w.lower().rstrip(".")
        for w in _WORD.findall(posting)
        if any(ch.isupper() or ch.isdigit() or ch in "+#./-" for ch in w.rstrip("."))
    }
    found = []
    for word in _WORD.findall(tailored):
        key = word.lower().rstrip(".")
        if len(key) < 3 or key in COMMON or key in have or key not in wanted:
            continue
        if key not in (f.lower() for f in found):
            found.append(word.rstrip("."))
    return found


def new_numbers(original: str, tailored: str) -> list[str]:
    """Numbers (metrics, percentages, counts) in the tailored resume that aren't in the original."""
    have = {n.strip().lower() for n in _NUMBER.findall(original)}
    found = []
    for n in _NUMBER.findall(tailored):
        key = n.strip().lower()
        if key not in have and key not in found:
            found.append(key)
    return found


def tailor(
    resume: str,
    posting: str,
    provider: Provider,
    company: str = "",
    role: str = "",
    background: str = "",
    questions: list[str] | None = None,
) -> Kit:
    questions = questions or DEFAULT_QUESTIONS
    prompt = TAILOR_PROMPT.format(
        company=company or "company not given",
        role=role or "role not given",
        posting=posting.strip()[:POSTING_CHARS],
        resume=resume.strip(),
        background=background.strip() or "(nothing beyond the resume)",
        questions="\n".join(f"- {q}" for q in questions),
    )
    parts = split_reply(provider.complete(TAILOR_SYSTEM, prompt))
    kit = Kit(
        resume=parts["RESUME"],
        changes=parts.get("CHANGES", ""),
        answers=parts.get("ANSWERS", ""),
        gaps=parts.get("GAPS", ""),
    )
    original = resume + "\n" + background
    kit.check_terms = unsupported_terms(original, kit.resume, posting)
    kit.check_numbers = new_numbers(original, kit.resume)
    return kit


def kit_markdown(kit: Kit, company: str, role: str, profile: str = "") -> str:
    title = " - ".join(p for p in (company, role) if p) or "Application kit"
    lines = [f"# {title}", ""]
    if kit.needs_review:
        lines += ["## Check these before you use the resume", ""]
        lines += [
            "These are in the tailored resume but not in your original. Delete any you don't "
            "really have.",
            "",
        ]
        if kit.check_terms:
            lines.append(f"- Words from the posting: {', '.join(kit.check_terms)}")
        if kit.check_numbers:
            lines.append(f"- New numbers: {', '.join(kit.check_numbers)}")
        lines.append("")
    lines += ["## Answers to paste into the form", "", kit.answers or "(none)", ""]
    lines += ["## Gaps to be ready to talk about", "", kit.gaps or "None", ""]
    lines += ["## What changed in the resume", "", kit.changes or "(not listed)", ""]
    if profile.strip():
        lines += ["## Your standing answers (from config/profile.md)", "", profile.strip(), ""]
    return "\n".join(lines)


def _inline(text: str) -> str:
    text = html.escape(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*(?!\s)(.+?)(?<!\s)\*(?!\*)", r"<em>\1</em>", text)
    return re.sub(
        r"\[([^\]]+)\]\((https?://[^)\s]+)\)",
        lambda m: f'<a href="{m.group(2)}">{m.group(1)}</a>',
        text,
    )


def resume_html(markdown: str, title: str = "Resume") -> str:
    """A print-ready page: open it in a browser and choose Print, then Save as PDF."""
    body: list[str] = []
    in_list = False
    for line in markdown.splitlines():
        stripped = line.strip()
        bullet = re.match(r"^[-*+]\s+(.*)", stripped)
        if in_list and not bullet:
            body.append("</ul>")
            in_list = False
        if not stripped or re.fullmatch(r"-{3,}|\*{3,}", stripped):
            continue
        heading = re.match(r"^(#{1,4})\s+(.*)", stripped)
        if heading:
            level = len(heading.group(1))
            body.append(f"<h{level}>{_inline(heading.group(2))}</h{level}>")
        elif bullet:
            if not in_list:
                body.append("<ul>")
                in_list = True
            body.append(f"<li>{_inline(bullet.group(1))}</li>")
        else:
            body.append(f"<p>{_inline(stripped)}</p>")
    if in_list:
        body.append("</ul>")
    style = (
        "body{font:10.5pt/1.35 Georgia,'Times New Roman',serif;max-width:7.5in;margin:.5in auto;"
        "color:#111}h1{font-size:18pt;margin:0 0 2pt;text-align:center}h1+p{text-align:center;"
        "margin-top:0}h2{font-size:11pt;text-transform:uppercase;letter-spacing:.04em;"
        "border-bottom:1px solid #999;margin:10pt 0 4pt}h3{font-size:10.5pt;margin:6pt 0 2pt}"
        "p{margin:2pt 0}ul{margin:2pt 0 4pt;padding-left:16pt}li{margin:1pt 0}a{color:inherit}"
        "@page{margin:.5in}@media print{body{margin:0}}"
    )
    return (
        '<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
        f"<title>{html.escape(title)}</title><style>{style}</style></head><body>\n"
        + "\n".join(body)
        + "\n</body></html>\n"
    )


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "job"
