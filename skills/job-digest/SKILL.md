---
name: job-digest
description: Build a daily, ranked digest of newly posted internships, co-ops, new-grad (BS/MS/PhD) and early-career roles across software, data, ML, product, quant, hardware, IT/security and UX, from SimplifyJobs, startup boards, Hacker News and company Greenhouse/Lever/Ashby feeds. Screens for values, visa/sponsorship and return-to-school rules, and scores fit. Read-only; never applies to anything.
---

# Job digest

Produce a short, numbered digest of roles posted since the last run, so the user can reply with "apply to 1, 3 and 9" and hand those picks to the `job-application` skill.

This is a **read-only research task**. Never apply to a job, submit a form, send a message, or edit the tracker.

## Inputs

Read these before starting:

- `config/profile.md`: graduation date, location tiers, career interests, timezone.
- `config/background.md`: skills, experience and projects used to judge fit.
- `config/screen.md` (optional): industries to exclude or flag.
- `config/jobagent.toml`: title keywords, max years of experience, which sources are on (`[sources]`, `[skill]`), the company watchlist, location tiers, profile skills, keyword screen and tracker settings. If it is missing, default to new-grad / entry-level software engineering with every source on and no watchlist.

**Role filter.** Everywhere below, "matching roles" means roles whose type is in the configured role types, whose seniority is in the configured levels, whose title passes the include/skip keywords, and that ask for no more than the configured years of experience. Only check sources that are switched on.

Work out today's date in the user's timezone first. The intended schedule is weekday mornings, shortly before the user does applications.

## Step 0: Run the jobagent CLI (recommended)

If `jobagent` is installed (`pip install -e .` in this repo), let it do the exact work:

```bash
git clone --depth 1 https://github.com/SimplifyJobs/New-Grad-Positions /tmp/simplify   # optional, faster
jobagent digest --format json --simplify-file /tmp/simplify/.github/scripts/listings.json
jobagent followups --format json
```

`digest` covers SimplifyJobs, the watchlist boards and Hacker News. It applies the date window (Mondays reach back to Friday), the role filter, cross-source dedupe, the **duplicate guard**, the keyword screen and location tiers, and returns each role with a 0–100 score and the reasons behind it. Its `errors` list names sources it couldn't read. Report them in one line.

Then do only what the CLI can't:
- Steps 1b (Y Combinator, Wellfound) and 1c, if switched on in `[skill]`.
- Review the screen: the CLI's keyword screen is a first pass. Judge each kept company's core business against `screen.md`.
- Verify the top candidates (Step 3), then write the digest (Step 4) using the CLI's ranking as a starting point, not a final answer.

Without the CLI, follow Steps 1–3 by hand.

## Step 1: SimplifyJobs lists

- Pick the list for the `[candidate] type`: `New-Grad-Positions` for new-grad, masters, phd and recent-grad; the current `Summer20XX-Internships` repo for internship and co-op (its `listings.json` covers off-season terms too, in the `terms` field).
- Clone it (e.g. `https://github.com/SimplifyJobs/New-Grad-Positions`) with `--depth 1`. Prefer the structured `.github/scripts/listings.json` (company, title, locations, url, date posted, active, category). Fall back to the "Software Engineering New Grad Roles" table in `README.md`. If cloning fails, use web fetch.
- Keep matching roles posted in the last 24 hours (use the listing's `category` for role families, `terms` for internship terms, and `degrees` to check the candidate's degree level). On Mondays, cover everything since Friday morning. Keep only active roles.
- **Filter in code, not by eye.** If posting dates can't be determined, say so instead of guessing.

## Eligibility checks (every source)

The CLI does these; without it, apply them by hand:

- **Visa / sponsorship:** if `needs_sponsorship` is true, drop postings that say they can't sponsor; if the candidate isn't a US citizen, drop postings that require citizenship, ITAR/export-control eligibility or a clearance. List dropped roles with the reason. Rank up postings that offer sponsorship or mention OPT/STEM OPT/CPT. Most postings say nothing; keep those.
- **Return to school:** for internships and co-ops, flag postings that require returning to school afterward. If the candidate graduates before or during that term, rank it down and say so; this is a common reason an internship is a non-starter for a final-year student.
- **Terms and graduation:** drop internships for terms the candidate didn't list; rank down internships that start after the candidate graduates.
- **Degree level:** if a posting lists degrees and the candidate's isn't among them (for example PhD-only), rank it down. Rank MS/PhD candidates up for postings that name their degree.
- **Deadlines:** read "apply by" / "applications close" dates. Drop passed deadlines and show upcoming ones.

See `docs/recruiting-calendar.md` for typical timing by candidate type.

## Duplicate guard (every source)

Skip roles already in the tracker, whatever their status: the same link (ignoring query parameters, `www` and trailing slashes), or the same company and role after removing noise like "New Grad", the year, "Remote", or a trailing "I". That catches reposts under a new link. List the skipped roles in one line, "Already applied (skipped): …", so nothing disappears silently. A different level at the same company ("Software Engineer II") is not a duplicate.

## Step 1b: Startup postings

Matching roles only (see the role filter above).

- **Y Combinator jobs:** the role page for each configured role type (for example `https://www.ycombinator.com/jobs/role/software-engineer`), plus the junior / new-grad filtered view if available. Mention that Work at a Startup needs the user's own login.
- **Hacker News "Who is hiring?":** find the current month's thread with the Algolia API (`https://hn.algolia.com/api/v1/search_by_date?tags=story,author_whoishiring&query=who%20is%20hiring`), then read `https://hn.algolia.com/api/v1/items/<id>`. Keep posts that match the role filter (for entry level: new grad, junior, early career, or no years required) and fit the location tiers. Only report comments created since the last run; on the first run of a month, report the best matches from the whole thread.
- **Wellfound:** try the location and remote role pages. It often blocks automated fetches; if so, say so in one line and move on.
- If a source can't be read, name it in one line and continue. Never invent postings or dates. If a board shows no dates, mark the date as unknown.
- If nothing new was posted anywhere, say so in one line and stop.

## Step 1b2: Company job boards (watchlist)

For each company in the `[[watchlist]]` of `jobagent.toml`, read its public job-board feed. These are official, documented, unauthenticated JSON endpoints:

| ATS | Endpoint | Useful fields |
|---|---|---|
| Greenhouse | `https://boards-api.greenhouse.io/v1/boards/<token>/jobs?content=true` | `title`, `location.name`, `absolute_url`, `updated_at`, `content` (HTML description) |
| Lever | `https://api.lever.co/v0/postings/<token>?mode=json` | `text` (title), `categories.location`, `categories.commitment`, `hostedUrl`, `createdAt` (ms epoch), `descriptionPlain` |
| Ashby | `https://api.ashbyhq.com/posting-api/job-board/<token>` | `jobs[].title`, `location`, `isRemote`, `employmentType`, `jobUrl`, `publishedAt`, `descriptionPlain` |
| Workday | POST `https://<host>/wday/cxs/<tenant>/<site>/jobs` with `{"appliedFacets":{},"limit":20,"offset":0}`, then GET `https://<host>/wday/cxs/<tenant>/<site><externalPath>` per job | list: `title`, `externalPath`, `locationsText`, `postedOn`; detail `jobPostingInfo`: `jobDescription` (HTML), `location`, `additionalLocations`, `startDate` (posting date), `externalUrl` |

- Fetch with code (curl or a short script), and filter by role filter and date window **in code**. For Workday the token is `<host>/<site>` and the tenant is the host's first label; read detail pages only for titles that pass the role filter. Greenhouse only exposes `updated_at`, so treat a job as new if it was updated in the window and wasn't in the last run's digest; say "updated" rather than "posted" for these.
- If a token returns 404, say so in one line (the company may have moved ATS) and continue.
- Put matches under a **"Watchlist"** section of the digest (see Step 4).

## Step 1c: Part-time student roles (optional)

Enable this section if `profile.md` says the user wants part-time work before graduating.

- Clone `https://github.com/SimplifyJobs/Summer2027-Internships` (or the current year's repo) and read `README-Off-Season.md` / `listings.json` for off-season roles. Keep roles that match the part-time location rule, are still open, and were posted in the same date window. Flag whether each posting says part-time.
- From the HN thread above, also keep posts mentioning part-time, intern, student or contract work.
- Run one web search for newly posted part-time student SWE roles, and include only postings you can open and confirm are open and recent.
- Flag any internship that requires returning to school afterward, or any full-time commitment.

## Step 2: Values screen (before ranking)

If `config/screen.md` exists, apply it to every source. It has two lists:

- **Exclude:** industries the user won't work in. List these only under "Everything else posted", with a short tag such as `(excluded: gambling)`.
- **Gray area:** keep and rank normally, but add a one-line note naming the concern so the user decides.

Judge by the company's core business. If you can't tell what a company does, say so in the note instead of guessing.

## Step 3: Judge fit

Compare each role to `config/background.md`:

- Graduation window or start date must cover the user's graduation date(s).
- Compare required skills to listed skills. Name any required skill the user doesn't list.
- Weight up the strongest-match areas and career interests in the background file. Weight down the weaker areas it lists.
- Rank by the location tiers in `profile.md`. Roles outside the country go under "Maybe" at best.
- Rank down, but don't drop, roles requiring a security clearance, and flag it.
- If the user doesn't need sponsorship, ignore sponsorship entirely.
- For the most promising postings only, open the application link to check graduation year, required skills, and hard blockers (required master's/PhD, years of experience, clearance). If a site is rate-limited, retry once later in the run, then say which postings couldn't be checked.

## Step 3b: Follow-ups on past applications

Skip this step if `[skill] follow_ups` is off or no tracker is configured. `jobagent followups --format json` computes the list below.

- Read the tracker set in `profile.md` (`applications.csv` or a Notion database). Fields used: Company, Role, Status, Date Applied, Contact, Next Step, Next Step Date. If the tracker can't be read, say so in one line and skip.
- Compute in code, using today's date:
  - **Due:** Status is `Applied`, Date Applied is at least `follow_up_after_days` ago (default 14), and Next Step doesn't show a follow-up was sent.
  - **Second nudge / close out:** a follow-up was sent at least 14 days ago (Next Step Date) and Status is still `Applied`. Suggest one final note, or marking it `Ghosted` after 45 days.
  - Skip any other status (OA, Recruiter Screen, Interviewing, Offer, Rejected, Withdrawn, Ghosted).
- If an email connector is available, search for messages from or about each due company since Date Applied. If one turns up, don't draft; list it as "Possible reply found: update Status" with the subject line.
- Pick at most 5, oldest first, and draft a message the user sends themselves:
  - Contact has an email: subject plus 3–4 sentences (under 90 words): role and date applied, one specific line tying real experience to the role, a polite ask about timeline.
  - Otherwise: a LinkedIn note under 300 characters, plus "Find: a recruiter or hiring manager for <team> at <company>". Never look up or guess anyone's name or contact details.
  - Use only the real background in `background.md`.

## Weekly summary (Fridays)

On Fridays (or when asked), add a short summary after the digest, or run it as its own scheduled task. Run `jobagent weekly` when available: applications sent this week versus last week, by type and source; all-time replies by status; follow-ups due; and a per-source table of applied, replies, positive replies (OA or later) and reply rate. Sources with too few applications say "too few to tell". Suggest dropping a source only when it has 10+ applications and no replies.

## Step 4: Write the digest

Short and scannable. Number every role in "Apply to these", "Watchlist", "Startups" and "Part-time student roles" with **one running sequence** across those sections. Omit any section with nothing new.

- **Top line:** counts per source, how many were excluded by the screen, how many are worth applying to.
- **Apply to these** (SimplifyJobs, at most 8, ranked): company, title, location, one line on fit, any catch, screen note if gray area, a "Lead with:" naming the resume experience to emphasize, and the link.
- **Watchlist** (company boards, at most 5): same fields as "Apply to these", plus the ATS.
- **Startups** (at most 5): same fields, plus stage/size and source, plus a "Reach out:" line naming the founder or contact given in the posting and a one-sentence hook. Never look up or guess contact details that aren't in the posting; otherwise say "apply via link".
- **Part-time student roles** (at most 5): same fields, plus hours per week and term if stated.
- **Maybe:** partial fits, one line each with the reason.
- **Everything else posted:** company and role only, with exclusion tags.
- **Follow-ups:** labeled F1, F2… (separate from the apply numbers). For each: company, role, days since applied, which rule triggered it, and the draft. If none are due, say so in one line. End with: "Reply 'sent F1' and I'll mark it followed up in the tracker."

State only what the list or posting says. If something couldn't be verified, say so.
