---
name: job-digest
description: Build a daily, ranked digest of newly posted entry-level software engineering roles from SimplifyJobs, startup boards and Hacker News, screened against your values and scored against your background. Read-only research; never applies to anything.
---

# Job digest

Produce a short, numbered digest of software engineering roles posted since the last run, so the user can reply with "apply to 1, 3 and 9" and hand those picks to the `job-application` skill.

This is a **read-only research task**. Never apply to a job, submit a form, or send a message.

## Inputs

Read these before starting:

- `config/profile.md`: graduation date, location tiers, career interests, timezone.
- `config/background.md`: skills, experience and projects used to judge fit.
- `config/screen.md` (optional): industries to exclude or flag.

Work out today's date in the user's timezone first. The intended schedule is weekday mornings, shortly before the user does applications.

## Step 1: New-grad postings (SimplifyJobs)

- Clone `https://github.com/SimplifyJobs/New-Grad-Positions` with `--depth 1`. Prefer the structured `.github/scripts/listings.json` (company, title, locations, url, date posted, active, category). Fall back to the "Software Engineering New Grad Roles" table in `README.md`. If cloning fails, use web fetch.
- Keep software engineering roles posted in the last 24 hours. On Mondays, cover everything since Friday morning. Keep only active roles.
- **Filter in code, not by eye.** If posting dates can't be determined, say so instead of guessing.

## Step 1b: Startup postings

Entry-level / new-grad roles only. Skip senior, staff, lead, and anything asking for 2+ years.

- **Y Combinator jobs:** `https://www.ycombinator.com/jobs/role/software-engineer`, plus the junior / new-grad filtered view if available. Mention that Work at a Startup needs the user's own login.
- **Hacker News "Who is hiring?":** find the current month's thread with the Algolia API (`https://hn.algolia.com/api/v1/search_by_date?tags=story,author_whoishiring&query=who%20is%20hiring`), then read `https://hn.algolia.com/api/v1/items/<id>`. Keep posts mentioning new grad, entry level, junior or early career that fit the location tiers. Only report comments created since the last run; on the first run of a month, report the best matches from the whole thread.
- **Wellfound:** try the location and remote role pages. It often blocks automated fetches; if so, say so in one line and move on.
- If a source can't be read, name it in one line and continue. Never invent postings or dates. If a board shows no dates, mark the date as unknown.
- If nothing new was posted anywhere, say so in one line and stop.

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

## Step 4: Write the digest

Short and scannable. Number every role in "Apply to these", "Startups" and "Part-time student roles" with **one running sequence** across those sections.

- **Top line:** counts per source, how many were excluded by the screen, how many are worth applying to.
- **Apply to these** (SimplifyJobs, at most 8, ranked): company, title, location, one line on fit, any catch, screen note if gray area, a "Lead with:" naming the resume experience to emphasize, and the link.
- **Startups** (at most 5): same fields, plus stage/size and source, plus a "Reach out:" line naming the founder or contact given in the posting and a one-sentence hook. Never look up or guess contact details that aren't in the posting; otherwise say "apply via link".
- **Part-time student roles** (at most 5): same fields, plus hours per week and term if stated.
- **Maybe:** partial fits, one line each with the reason.
- **Everything else posted:** company and role only, with exclusion tags.

State only what the list or posting says. If something couldn't be verified, say so.
