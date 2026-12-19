# Claude Job Application Agent

An AI agent workflow, built as [Claude Code](https://claude.com/claude-code) skills, that finds new entry-level software engineering roles every morning, ranks them against my background, and then handles the tedious parts of applying: tailoring the resume, filling in the form, and logging the result. **A human picks every job and reviews every application before it is submitted.**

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
 │  Wellfound          ─┘   │                  │  4. PAUSE on review page ◀── human OK │
 │                          │                  │  5. submit, log row in tracker        │
 │  filter by date (code)   │                  │                                       │
 │  values screen           │                  │  stops for: CAPTCHA, sign-in, codes,  │
 │  fit score vs background │                  │  unknown required questions, fees,    │
 │  rank + number           │                  │  assessments, e-signatures            │
 └──────────────────────────┘                  └───────────────────────────────────────┘
```

### 1. Daily digest ([`skills/job-digest`](skills/job-digest/SKILL.md))

Runs as a scheduled task on weekday mornings. It:

- Pulls new postings from the [SimplifyJobs New-Grad list](https://github.com/SimplifyJobs/New-Grad-Positions) (cloned and filtered **in code** by posted date, not eyeballed), Y Combinator's job board, the Hacker News "Who is hiring?" thread (via the Algolia API), and Wellfound.
- Optionally adds part-time student roles from the SimplifyJobs off-season internship list.
- Applies a configurable **values screen** (industries to exclude or flag).
- Scores each role against a summary of my resume: graduation window, required skills I don't have, location tier, clearance requirements.
- Outputs one numbered list across sections, so I can reply "apply to 1, 3 and 9". For startups it adds a "Reach out:" line with the contact named in the posting and a one-sentence hook.

It is strictly read-only: it never applies or sends anything.

### 2. Applications ([`skills/job-application`](skills/job-application/SKILL.md))

For each job I pick, the agent:

1. Reads the full posting.
2. Tailors my resume with the [resume-tailoring skill](https://github.com/varunr89/resume-tailoring-skill) by Varun Ramesh, saving MD, DOCX and PDF. It may only reword, reorder and emphasize real experience, never invent it.
3. Fills in the application in my own browser, using standing answers from a private profile file.
4. **Stops on the final review page** and tells me what's on it. It submits only after I say yes for that job.
5. Logs the submitted application in a Notion database.

Anything that needs a human (CAPTCHAs, account sign-ups, verification codes, assessments, fees, e-signatures, or a required question it can't answer truthfully) gets collected and asked about together, while the agent moves on to the next job.

### Design choices

- **Human in the loop by default.** Job choice and final submit are always the human's. "Auto submit" exists as a switch, but review-first is the default.
- **Factual integrity.** The resume step can't add skills, titles or results. Written answers come only from real background.
- **Deterministic where it matters.** Date filtering runs as code over structured listing data, so "posted since yesterday" is exact.
- **Batch the interruptions.** Blockers are collected and asked about at once instead of interrupting per job.
- **Field notes as memory.** [`docs/portal-notes.md`](docs/portal-notes.md) records how Greenhouse, Lever, Rippling, Oracle, SmartRecruiters and others behave under automation, so later runs don't rediscover the same quirks.

## Setup

1. Install the skills: copy `skills/job-digest` and `skills/job-application` into `~/.claude/skills/` (or your project's `.claude/skills/`).
2. Install the third-party [resume-tailoring skill](https://github.com/varunr89/resume-tailoring-skill) per its README.
3. Copy the config templates and fill them in (the real files are git-ignored):
   ```bash
   cp config/profile.example.md config/profile.md
   cp config/background.example.md config/background.md
   cp config/screen.example.md config/screen.md   # optional
   ```
4. Put your base resume (Markdown) in a resume library folder and point `profile.md` at it.
5. Set up a tracker. The reference setup uses a Notion database with the fields listed in the application skill.
6. Schedule the digest: a weekday-morning scheduled Claude task that runs the `job-digest` skill.
7. Give the agent access to your browser (for example, Claude in Chrome) so it can fill forms where you are already signed in.

Then, each morning: read the digest, reply with the numbers you want, and review each application before it goes out.

## Repository layout

```
skills/
  job-digest/SKILL.md        daily research + ranking
  job-application/SKILL.md   tailor, fill, pause, log
config/
  profile.example.md         standing answers for forms (template)
  background.example.md      resume summary for fit scoring (template)
  screen.example.md          industries to exclude / flag (template)
docs/
  portal-notes.md            how common ATS portals behave under automation
THIRD_PARTY.md               credits for the resume-tailoring skill
```

## Credits

Resume tailoring uses [resume-tailoring-skill](https://github.com/varunr89/resume-tailoring-skill) by Varun Ramesh (MIT). It is not included in this repository. See [`THIRD_PARTY.md`](THIRD_PARTY.md).

Job listings come from [SimplifyJobs](https://github.com/SimplifyJobs), Y Combinator, Hacker News and Wellfound. Respect each site's terms of use.

## License

MIT. See [`LICENSE`](LICENSE).
