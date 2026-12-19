# Claude Job Application Agent

An AI agent workflow, built as [Claude Code](https://claude.com/claude-code) skills, that finds newly posted jobs every morning (entry-level software engineering by default, configurable), ranks them against my background, and then handles the tedious parts of applying: tailoring the resume, filling in the form, and logging the result. **A human picks every job and reviews every application before it is submitted.**

I designed this workflow with Claude Code while applying to new-grad roles. It's mostly prompt and workflow design rather than traditional code: the "program" is a set of instructions, rules and guardrails that an LLM agent follows using a browser, a shell, and a tracker.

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
 │  filter by date (code)   │                  │                                       │
 │  values screen           │                  │  stops for: CAPTCHA, sign-in, codes,  │
 │  fit score vs background │                  │  unknown required questions, fees,    │
 │  rank + number           │                  │  assessments, e-signatures            │
 └──────────────────────────┘                  └───────────────────────────────────────┘
```

### 1. Daily digest ([`skills/job-digest`](skills/job-digest/SKILL.md))

Runs as a scheduled task on weekday mornings. It:

- Pulls new postings from the [SimplifyJobs New-Grad list](https://github.com/SimplifyJobs/New-Grad-Positions) (cloned and filtered **in code** by posted date, not eyeballed), Y Combinator's job board, the Hacker News "Who is hiring?" thread (via the Algolia API), Wellfound, and a **watchlist of companies** checked directly through their public Greenhouse, Lever and Ashby job-board APIs.
- Searches for the role types and seniority levels you configure in `config/sources.md` (for example backend + data engineering internships), not just new-grad SWE.
- Optionally adds part-time student roles from the SimplifyJobs off-season internship list.
- Applies a configurable **values screen** (industries to exclude or flag).
- Scores each role against a summary of my resume: graduation window, required skills I don't have, location tier, clearance requirements.
- **Tracks follow-ups:** flags applications with no reply after two weeks (optionally checking your inbox for replies first) and drafts a short follow-up email or LinkedIn note for you to send yourself. Nothing is sent automatically.
- Outputs one numbered list across sections, so I can reply "apply to 1, 3 and 9". For startups it adds a "Reach out:" line with the contact named in the posting and a one-sentence hook.

It is strictly read-only: it never applies or sends anything.

### 2. Applications ([`skills/job-application`](skills/job-application/SKILL.md))

For each job I pick, the agent:

1. Reads the full posting.
2. Tailors my resume with the [resume-tailoring skill](https://github.com/varunr89/resume-tailoring-skill) by Varun Ramesh, saving MD, DOCX and PDF. It may only reword, reorder and emphasize real experience, never invent it.
3. Fills in the application in my own browser, using standing answers from a private profile file.
4. **Stops on the final review page** and tells me what's on it. It submits only after I say yes for that job.
5. Logs the submitted application in a tracker (a CSV file or a Notion database).

Anything that needs a human (CAPTCHAs, account sign-ups, verification codes, assessments, fees, e-signatures, or a required question it can't answer truthfully) gets collected and asked about together, while the agent moves on to the next job.

### Design choices

- **Human in the loop by default.** Job choice and final submit are always the human's. "Auto submit" exists as a switch, but review-first is the default.
- **Factual integrity.** The resume step can't add skills, titles or results. Written answers come only from real background.
- **Deterministic where it matters.** Date filtering runs as code over structured listing data, so "posted since yesterday" is exact.
- **Batch the interruptions.** Blockers are collected and asked about at once instead of interrupting per job.
- **Field notes as memory.** [`docs/portal-notes.md`](docs/portal-notes.md) records how Greenhouse, Lever, Rippling, Oracle, SmartRecruiters and others behave under automation, so later runs don't rediscover the same quirks.

## Results so far

> Early numbers: about two weeks of data from my own job search (December 7–18, 2026). I'll update this as more comes in.

| | Before | With this workflow |
|---|---|---|
| Applications per week | ~1–2 (my estimate) | ~10 on average; 17 in the most recent week |
| Total submitted | n/a | 21 in two weeks |
| Applications per active day | n/a | ~2.6 (range 1–7) |
| Response / interview rate | n/a | to be updated |

Every one of those applications was picked by me and reviewed on the final page before it was submitted. The speedup comes from removing the tedious parts (finding roles, tailoring the resume, filling in forms, logging), not from skipping the human review.

## Quick start

You need [Claude Code](https://claude.com/claude-code). Everything else is optional.

```bash
git clone https://github.com/humzamshaikh/claude-job-application-agent.git
cd claude-job-application-agent
./install.sh                 # or ./install.sh --project to install into ./.claude/skills
git clone https://github.com/varunr89/resume-tailoring-skill.git ~/.claude/skills/resume-tailoring
```

`install.sh` copies the two skills into `~/.claude/skills/`, creates your private `config/profile.md`, `background.md`, `screen.md` and `sources.md` from the templates (all git-ignored), and creates an empty `applications.csv` tracker. It never overwrites files that already exist.

Then:

1. **Fill in your details.** `profile.md` holds standing answers for forms, `background.md` is a resume summary used for fit scoring, `screen.md` (optional) lists industries to exclude or flag, and `sources.md` sets role types, seniority, which sources are on, and your company watchlist.
2. **Add your resume.** Put a Markdown base resume in a folder and set its path in `profile.md`.
3. **Try the digest.** In Claude Code, ask: "run the job-digest skill". See [`examples/sample-digest.md`](examples/sample-digest.md) for what the output looks like.
4. **Apply.** Reply with the numbers you want ("apply to 1 and 4"). For form filling, give Claude browser access (for example, [Claude in Chrome](https://claude.com/chrome)) so it can work where you're already signed in. Without it, the agent can still tailor resumes and draft answers for you to paste.
5. **Schedule it (optional).** Run the digest on weekday mornings as a scheduled Claude task, or with any scheduler that runs `claude -p "run the job-digest skill"`.

### Tracking: CSV or Notion

By default, submitted applications are appended to `applications.csv` (Company, Role, Type, Location, Job Link, Date Applied, Status, Notes, Contact, Next Step, Next Step Date). The last three power follow-up tracking. It opens in Excel, Numbers or Google Sheets.

To use Notion instead, create a database with those same fields, connect the Notion connector to Claude, and set `Tracker:` in `profile.md` to the database URL.

## Repository layout

```
skills/
  job-digest/SKILL.md        daily research + ranking
  job-application/SKILL.md   tailor, fill, pause, log
config/
  profile.example.md         standing answers for forms (template)
  background.example.md      resume summary for fit scoring (template)
  screen.example.md          industries to exclude / flag (template)
  sources.example.md         role types, sources, company watchlist (template)
docs/
  portal-notes.md            how common ATS portals behave under automation
examples/
  sample-digest.md           illustrative digest output (made-up companies)
  applications.example.csv   empty CSV tracker
install.sh                   quick-start installer
CONTRIBUTING.md              how to add sources, portal notes and fixes
.github/                     issue and pull request templates
THIRD_PARTY.md               credits for the resume-tailoring skill
```

## Contributing

New sources, portal notes and fixes are welcome. See [`CONTRIBUTING.md`](CONTRIBUTING.md).

## Credits

Resume tailoring uses [resume-tailoring-skill](https://github.com/varunr89/resume-tailoring-skill) by Varun Ramesh (MIT). It is not included in this repository. See [`THIRD_PARTY.md`](THIRD_PARTY.md).

Job listings come from [SimplifyJobs](https://github.com/SimplifyJobs), Y Combinator, Hacker News, Wellfound, and companies' public Greenhouse, Lever and Ashby boards. Respect each site's terms of use.

## License

MIT. See [`LICENSE`](LICENSE).
