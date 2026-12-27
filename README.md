# Claude Job Application Agent

[![CI](https://github.com/humzamshaikh/claude-job-application-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/humzamshaikh/claude-job-application-agent/actions/workflows/ci.yml)

**📖 Guide site: [humzamshaikh.github.io/claude-job-application-agent](https://humzamshaikh.github.io/claude-job-application-agent/)**: setup walkthrough, a profile picker that builds your config, and an FAQ.

An AI agent workflow, built as [Claude Code](https://claude.com/claude-code) skills, that finds newly posted internships, new-grad and early-career roles every morning (software, data, ML, product, quant, hardware and more), ranks them against my background, and then handles the tedious parts of applying: tailoring the resume, filling in the form, and logging the result. **A human picks every job and reviews every application before it is submitted.**

**Don't use Claude?** The digest, ranking, resume tailoring, form answers, follow-ups and weekly summary also work with **ChatGPT, Gemini, Copilot or a free local model**. See [Use it with any AI](#use-it-with-any-ai). Filling in the form for you is the one part that needs Claude Code today.

I designed this workflow with Claude Code while applying to new-grad roles. It has two halves: **Claude skills** (instructions, rules and guardrails the agent follows using a browser, a shell and a tracker) for the parts that need judgment, and **`jobagent`, a small tested Python package** for the parts that need to be exact: fetching postings, date windows, deduplication, scoring, and tracking.

## Who it's for

College students and recent grads, across the roles they usually go for:

| Candidate type (`[candidate] type`) | What changes |
|---|---|
| `internship` / `co-op` | Reads the SimplifyJobs internship list, requires intern/co-op titles, filters by term (Summer 2027, Fall 2026…), and flags "must return to school" clauses that conflict with your graduation date |
| `new-grad` | New-grad list, skips intern and senior titles, up to 1 year of experience |
| `masters` / `phd` | Up to 2 years, ranks up postings that name your degree, ranks down ones that exclude it |
| `recent-grad` | Graduated in the last two years: up to 2 years of experience, past grad years count as a fit |

Role families (pick any): **software**, **data** (science, analytics, data engineering), **ml_ai**, **product** (PM, APM, TPM), **quant**, **hardware** (embedded, firmware, FPGA), **it_security**, **ux**.

**International students:** set `needs_sponsorship` and `work_authorization` (F-1 OPT/STEM OPT/CPT, H-1B, permanent resident…). Postings that can't sponsor or require citizenship or a clearance are excluded with the reason; postings that offer sponsorship or mention OPT get a boost.

`jobagent init` asks all of this one question at a time. See [`examples/configs/`](examples/configs) for ready-made setups (summer data intern, MS international ML, recent-grad PM, hardware co-op, PhD research) and [`docs/recruiting-calendar.md`](docs/recruiting-calendar.md) for when each kind of role usually opens.

## How it works

```
 weekday morning (scheduled)                    on demand: "apply to 1, 3 and 4"
 ┌──────────────────────────┐                  ┌───────────────────────────────────────┐
 │  job-digest skill        │                  │  job-application skill (per job)      │
 │                          │   numbered list  │                                       │
 │  SimplifyJobs repo  ─┐   │ ───────────────▶ │  1. read posting                      │
 │  YC jobs            ─┼─▶ │   human picks    │  2. tailor resume (resume-tailoring)  │
 │  HN "Who is hiring" ─┤   │                  │  3. fill form in user's browser       │
 │  Wellfound          ─┤   │                  │  4. PAUSE on review page ◀── human OK │
 │  Greenhouse/Lever/  ─┘   │                  │  5. submit, log row in tracker        │
 │  Ashby watchlist         │                  │                                       │
 │  jobagent CLI (code):    │                  │                                       │
 │   date window, dedupe,   │                  │  stops for: CAPTCHA, sign-in, codes,  │
 │   duplicate guard, score │                  │  unknown required questions, fees,    │
 │  Claude: judge + write   │                  │  assessments, e-signatures            │
 └──────────────────────────┘                  └───────────────────────────────────────┘
```

### 1. Daily digest ([`skills/job-digest`](skills/job-digest/SKILL.md))

Runs as a scheduled task on weekday mornings. It:

- Pulls new postings from the [SimplifyJobs New-Grad list](https://github.com/SimplifyJobs/New-Grad-Positions) (cloned and filtered **in code** by posted date, not eyeballed), Y Combinator's job board, the Hacker News "Who is hiring?" thread (via the Algolia API), Wellfound, and a **watchlist of companies** checked directly through their public Greenhouse, Lever, Ashby and Workday job-board APIs.
- Searches for the role types and seniority levels you configure in `config/jobagent.toml` (for example backend + data engineering internships), not just new-grad SWE.
- **Duplicate guard:** skips anything already in your tracker, including reposts under a new link (same company and role after normalizing titles like "Software Engineer I, New Grad 2027").
- Optionally adds part-time student roles from the SimplifyJobs off-season internship list.
- Applies a configurable **values screen** (industries to exclude or flag).
- Scores each role against a summary of my resume: graduation window, required skills I don't have, location tier, clearance requirements.
- **Weekly summary:** every Friday, applications sent vs. last week, replies by status, and which sources actually get replies, so weak sources can be dropped.
- **Tracks follow-ups:** flags applications with no reply after two weeks (optionally checking your inbox for replies first) and drafts a short follow-up email or LinkedIn note for you to send yourself. Nothing is sent automatically.
- Outputs one numbered list across sections, so I can reply "apply to 1, 3 and 9". For startups it adds a "Reach out:" line with the contact named in the posting and a one-sentence hook.

It is strictly read-only: it never applies or sends anything.

### 2. Applications ([`skills/job-application`](skills/job-application/SKILL.md))

For each job I pick, the agent:

1. Reads the full posting.
2. Tailors my resume with the [resume-tailoring skill](https://github.com/varunr89/resume-tailoring-skill) by Varun Ramesh, saving MD, DOCX and PDF. It may only reword, reorder and emphasize real experience, never invent it.
3. Fills in the application in my own browser, using standing answers from a private profile file.
4. **Stops on the final review page** and tells me what's on it. It submits only after I say yes for that job.
5. Logs the submitted application in a tracker (a CSV file, a Google Sheet, or a Notion database).

When a form asks something new, the answer is saved to the profile so it's only asked once.

Anything that needs a human (CAPTCHAs, account sign-ups, verification codes, assessments, fees, e-signatures, or a required question it can't answer truthfully) gets collected and asked about together, while the agent moves on to the next job.

### 3. Company watch ([`skills/company-watch`](skills/company-watch/SKILL.md))

Name a company ("watch Stripe for me", or paste any job link from it) and the agent finds its Greenhouse, Lever, Ashby or **Workday** board. Every weekday it checks those boards and tells you only about **new** roles that fit your settings: graduation date, return-to-school rules, visa wording, roles you've already applied to. It remembers what it has already shown you, and if a board can't be read, it says so instead of staying quiet. Boards on systems it can't read (iCIMS, Oracle, a company's own site) go on a "check by hand" list that each run reminds you about.

```bash
jobagent watch add "Ramp"                        # by name (Greenhouse, Ashby, Lever)
jobagent watch add "https://acme.wd5.myworkdayjobs.com/Careers/job/..."   # by link (Workday too)
jobagent watch run                               # new roles that fit, since the last run
```

### Design choices

- **Human in the loop by default.** Job choice and final submit are always the human's. "Auto submit" exists as a switch, but review-first is the default.
- **Factual integrity.** The resume step can't add skills, titles or results. Written answers come only from real background.
- **Deterministic where it matters.** Date windows, dedupe and scoring run as tested code, so "posted since yesterday" is exact and every score comes with its reasons.
- **Batch the interruptions.** Blockers are collected and asked about at once instead of interrupting per job.
- **Field notes as memory.** [`docs/portal-notes.md`](docs/portal-notes.md) records how Greenhouse, Lever, Rippling, Oracle, SmartRecruiters and others behave under automation, so later runs don't rediscover the same quirks.

## The `jobagent` CLI

A dependency-free Python 3.11+ package ([`src/jobagent`](src/jobagent)) that the digest skill calls. Claude handles judgment; the code handles what must be exact. The AI commands are optional and use the provider you configure under `[ai]`.

| Command | What it does |
|---|---|
| `jobagent init --resume resume.md` | Guided setup. Pre-fills contact and education from your resume, asks the rest one question at a time (demographics default to "Decline to self-identify"), then asks what you're looking for (candidate type, role families, degree, terms, visa status) and writes both `profile.md` and `jobagent.toml`. |
| `jobagent digest --format json\|md` | Fetches SimplifyJobs, Greenhouse/Lever/Ashby boards and HN; applies the date window, role filter, dedupe, duplicate guard, keyword screen and location tiers; returns roles with a 0–100 score and the reasons behind it. Also checks visa/sponsorship wording, return-to-school clauses, internship terms, degree level and deadlines. |
| `jobagent followups` | Applications due for a follow-up (14 days with no reply), a second nudge, or closing out. |
| `jobagent weekly` | Weekly summary: sent vs. last week, replies by status, reply rate by source. |
| `jobagent log …` / `jobagent followed-up <company>` | Write to the tracker (CSV or Google Sheet). |
| `jobagent profile learn --question … --answer …` | Save an answer to a new form question so it's never asked again. |
| `jobagent digest --ai` | Re-ranks the top roles with your own AI (OpenAI, Gemini, Claude or local Ollama) and adds a fit score, a reason and the biggest gap. |
| `jobagent tailor --resume … --job <link>` | Tailors your resume to one posting and drafts form answers with your AI. Writes `resume.md`, a print-to-PDF `resume.html` and `kit.md`, and flags any skill or number that wasn't in your original resume. |
| `jobagent watch add <company or job link>` / `watch run` / `watch list` | Company watch: finds a company's Greenhouse, Lever, Ashby or Workday board, then reports only new roles that fit you on each run and names any board it couldn't read. |
| `jobagent ai check` | One-word test that your `[ai]` provider, key and model work. |

Example `digest --format md` output, generated from the test fixtures (made-up companies):

```
Fetched 10, in window 9, role match 7, unique 6, excluded by screen 1, already applied 1.

1. **Northwind Payments**: Software Engineer, New Grad 2027 (San Francisco, CA) [score 79]
   - simplify (also on greenhouse:northwind), posted Dec 20: https://example.com/northwind/swe
   - Why: +20 first-choice location; +3 skills match: python; -4 mentions skills you don't list: go, kubernetes; +10 graduation window includes [2027]
2. **Litware**: Software Engineer I (Remote - US) [score 76]
   - lever:litware, posted Dec 20: https://example.com/lever/lv1

Already applied (skipped): Contoso Cloud Inc. (same company and role (likely a repost))

Excluded: Lucky Dice Co (excluded: gambling)

Sources not read: Moved Co (lever:movedco): https://api.lever.co/v0/postings/movedco?mode=json: HTTP Error 404: Not Found
```

**Quality:** 106 pytest tests run against saved sample API responses (no live network), plus ruff linting and formatting, checked in CI on Python 3.11–3.13.

```bash
pip install -e ".[dev]"
pytest && ruff check . && ruff format --check .
```

## Results so far

> Early numbers: about two weeks of data from my own job search (December 7–18, 2026). I'll update this as more comes in.

| | Before | With this workflow |
|---|---|---|
| Applications per week | ~1–2 (my estimate) | ~10 on average; 17 in the most recent week |
| Total submitted | n/a | 21 in two weeks |
| Applications per active day | n/a | ~2.6 (range 1–7) |
| Response / interview rate | n/a | to be updated |

Every one of those applications was picked by me and reviewed on the final page before it was submitted. The speedup comes from removing the tedious parts (finding roles, tailoring the resume, filling in forms, logging), not from skipping the human review.

## Use it with any AI

| | Claude Code | ChatGPT, Gemini, Copilot | `jobagent` + your API key or Ollama |
|---|---|---|---|
| Daily digest and ranking | Yes | Paste the digest | Yes (`digest --ai`) |
| Tailored resume and form answers | Yes | Yes | Yes (`tailor`) |
| Fills in the application form | Yes, pauses for your review | Copy and paste | Copy and paste |
| Follow-ups and weekly summary | Yes | Paste your tracker | Yes |

- **ChatGPT Custom GPT, Gemini Gem, or any assistant with custom instructions:** paste [`prompts/job-assistant.md`](prompts/job-assistant.md) as the instructions and add your `background.md`, `profile.md` and resume as knowledge files.
- **One-off chats:** [`prompts/tailor-resume.md`](prompts/tailor-resume.md) and [`prompts/rank-digest.md`](prompts/rank-digest.md).
- **Codex, Cursor, Copilot agent, Gemini CLI:** open the repo. They read [`AGENTS.md`](AGENTS.md).
- **Command line with your own key:** set `provider = "openai"` (or `gemini`, `claude`, `ollama`) under `[ai]` in `jobagent.toml`, then run `jobagent tailor`.

Step-by-step setup for each: [`docs/other-ai-tools.md`](docs/other-ai-tools.md). The rules don't change: you pick every job, nothing is submitted without you, and nothing goes on your resume that you don't have.

## Quick start

This is the Claude Code setup. For other AI tools, see [above](#use-it-with-any-ai) (`./install.sh --no-claude`).

```bash
git clone https://github.com/humzamshaikh/claude-job-application-agent.git
cd claude-job-application-agent
./install.sh                 # or ./install.sh --project to install into ./.claude/skills
git clone https://github.com/varunr89/resume-tailoring-skill.git ~/.claude/skills/resume-tailoring
```

`install.sh` copies the two skills into `~/.claude/skills/`, installs the `jobagent` CLI (if Python 3.11+ is available), creates your private `config/background.md`, `screen.md` and `jobagent.toml` from the templates (all git-ignored), and creates an empty `applications.csv` tracker. It never overwrites files that already exist.

Then:

1. **Set up your profile.** Run `jobagent init --resume path/to/resume.md`. It pre-fills what it can from your resume and asks the rest, writing `config/profile.md` (standing answers for forms). Then fill in `background.md` (a resume summary used for fit scoring), adjust `jobagent.toml` (role types, seniority, sources, company watchlist, locations) and, optionally, `screen.md` (industries to exclude or flag).
2. **Add your resume.** Put a Markdown base resume in a folder and set its path in `profile.md`.
3. **Try the digest.** In Claude Code, ask: "run the job-digest skill". See [`examples/sample-digest.md`](examples/sample-digest.md) for what the output looks like.
4. **Apply.** Reply with the numbers you want ("apply to 1 and 4"). For form filling, give Claude browser access (for example, [Claude in Chrome](https://claude.com/chrome)) so it can work where you're already signed in. Without it, the agent can still tailor resumes and draft answers for you to paste.
5. **Schedule it (optional).** Run the digest on weekday mornings as a scheduled Claude task, or with any scheduler that runs `claude -p "run the job-digest skill"`.

### Tracking: CSV, Google Sheets or Notion

By default, submitted applications are appended to `applications.csv` (Company, Role, Type, Location, Job Link, Date Applied, Status, Notes, Contact, Next Step, Next Step Date, Source). Contact and the Next Step fields power follow-ups; Source powers the weekly per-source stats.

To use **Google Sheets**, `pip install -e ".[sheets]"`, create a sheet with those column headers (or leave it empty and jobagent adds them), share it with a Google service account, and set `backend = "gsheets"`, `sheet_id` and `credentials_file` under `[tracker]` in `jobagent.toml`. Keep the key file outside the repo. Claude can also update the sheet through the Google Sheets connector. It opens in Excel, Numbers or Google Sheets.

To use Notion instead, create a database with those same fields, connect the Notion connector to Claude, and set `Tracker:` in `profile.md` to the database URL.

## Repository layout

```
src/jobagent/                Python package (presets, fetchers, filters, eligibility, scoring, tracker, weekly, profile, CLI)
src/jobagent/ai/             optional AI ranking and tailoring (OpenAI, Gemini, Claude, Ollama)
prompts/                     paste-in prompts for ChatGPT, Gemini and other assistants
AGENTS.md                    instructions for Codex, Cursor, Copilot and other coding agents
tests/                       pytest suite + saved sample API responses
skills/
  job-digest/SKILL.md        daily research + ranking
  job-application/SKILL.md   tailor, fill, pause, log
  company-watch/SKILL.md     weekday check of named companies' boards; new roles only
config/
  profile.example.md         standing answers for forms (template)
  background.example.md      resume summary for fit scoring (template)
  screen.example.md          industries to exclude / flag (template)
  jobagent.example.toml      role types, sources, watchlist, scoring, tracker (template)
docs/
  portal-notes.md            how common ATS portals behave under automation
  recruiting-calendar.md     typical timing by candidate type; visa notes
  other-ai-tools.md          setup for ChatGPT, Gemini, coding agents and API keys
examples/
  configs/                   ready-made [candidate] setups
  sample-digest.md           illustrative digest output (made-up companies)
  applications.example.csv   empty CSV tracker
install.sh                   quick-start installer
site/                        GitHub Pages guide (static HTML/CSS/JS, deployed by Actions)
CONTRIBUTING.md              how to add sources, portal notes and fixes
.github/                     CI workflow, issue and pull request templates
THIRD_PARTY.md               credits for the resume-tailoring skill
```

## Contributing

New sources, portal notes and fixes are welcome. See [`CONTRIBUTING.md`](CONTRIBUTING.md).

## Credits

Resume tailoring uses [resume-tailoring-skill](https://github.com/varunr89/resume-tailoring-skill) by Varun Ramesh (MIT). It is not included in this repository. See [`THIRD_PARTY.md`](THIRD_PARTY.md).

Job listings come from [SimplifyJobs](https://github.com/SimplifyJobs), Y Combinator, Hacker News, Wellfound, and companies' public Greenhouse, Lever and Ashby boards. Respect each site's terms of use.

## License

MIT. See [`LICENSE`](LICENSE).
