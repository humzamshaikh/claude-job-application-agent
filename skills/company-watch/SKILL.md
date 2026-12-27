---
name: company-watch
description: Watch specific companies' job boards and report only new roles that fit the user. Use when the user names a company to keep an eye on ("watch Stripe for me", "tell me when Ramp posts new-grad roles"), and on each scheduled weekday run. Finds the company's Greenhouse, Lever, Ashby or Workday board, remembers what was already shown, and says plainly when a board can't be read. Read-only; never applies.
---

# Company watch

The user names companies they care about. On weekdays, check those companies' job boards and tell the user only about **new** roles that fit them. If nothing new fits, stay quiet or say so in one line.

This is a **read-only research task**. Never apply, submit, sign in, or contact anyone.

## Inputs

- `config/jobagent.toml`: `[candidate]` (type, role families, graduation, visa), `[search]`, `[locations]`, `[[watchlist]]` (the watched companies) and `[watch] seen_file`.
- `config/background.md`: skills and experience, to judge fit.
- The tracker (`applications.csv`, a Google Sheet or Notion): roles already applied to are never reported again.

## When the user names a company

1. Find its board with the CLI:

   ```bash
   jobagent watch add "Stripe"                   # by name: tries Greenhouse, Ashby and Lever
   jobagent watch add "<any job link from them>"  # by link: also covers Workday
   ```

   - If it prints **several boards** (the name matches more than one), show them to the user with the open-role counts and sample titles, recommend the likeliest (usually the one with many open roles whose sample titles match the company), and re-run with `--pick N` once they confirm. If one board was found, show its sample title so they can confirm it's the right company.
   - If **nothing is found** by name, the company probably uses Workday or its own site. Ask the user for a link to any one of the company's job postings (or open the company's careers page yourself and follow a job link), then run `jobagent watch add <link>`.
   - If the board runs on a system jobagent can't read (iCIMS, SmartRecruiters, Oracle, SuccessFactors, Taleo, a custom site), **tell the user plainly**: "I can't read <Company>'s job board automatically." If you have web fetch or a browser, offer to check that careers page on each run instead, and add it to `manual` under `[watch]` in `jobagent.toml` (`"Company | careers URL"`) so every run lists it.

2. Optionally run `jobagent watch run --baseline --company "<Company>"` if the user only wants roles posted from now on. Otherwise the first run lists every open role that fits.

3. **Schedule it** for weekday mornings if no schedule exists yet: a scheduled Claude task that says "run the company-watch skill", or any scheduler running `claude -p "run the company-watch skill"` (cron: `0 9 * * 1-5`). One schedule covers every watched company. Tell the user the schedule in their time zone.

## Each run

```bash
jobagent watch run --format json
```

It checks every watched board, filters by the user's role settings and eligibility (graduation date, return-to-school clauses, visa and clearance wording, terms, degree), skips roles already in the tracker, remembers everything it has seen in `seen_file`, and returns:

- `fits`: new roles that pass, with score, reasons, flags and the full description.
- `other_new`: new roles that don't fit (titles only). Don't list them. A count is enough.
- `errors`: boards that couldn't be read.
- `manual`: boards jobagent can't read. Check each with web fetch or a browser if you can (compare against what you reported before, kept in `seen_file`'s folder as notes), otherwise remind the user to look.

Then:

1. For each fit, read the description and judge it against `background.md`. Drop anything clearly wrong for the user (for example a senior role the title filter missed) and say why in a few words.
2. Report in this shape, numbering roles so the user can reply "apply to 2":

   ```
   Company watch, <weekday date>: <N> new roles that fit
   1. <Company>: <Title> (<location>). <one line on fit, and the biggest gap>. <link>
      Flags: <return to school / sponsorship / closes <date>, if any>
   Couldn't read: <Company> (<reason>). Check <careers URL> yourself, or send me a new job link.
   ```

3. If nothing new fits and every board was read, post nothing on a scheduled run, or a single line ("Nothing new at Stripe or Ramp today") when the user asked directly.
4. **Always report unreadable boards**, even when there is nothing else to say: the user is relying on the watch, so a silent failure is worse than a short note. If the same board fails on several runs in a row, suggest re-adding it with a fresh job link (the company may have changed systems).
5. Hand roles the user picks to the `job-application` skill. Never start an application on your own.

## Without the CLI

Use the public endpoints in the `job-digest` skill (Step 1b2), keep a JSON file of posting URLs already reported (`config/watch-seen.json`), and apply the same filters by hand. Filter by date and seen-list **in code**, not by eye.

## Other AI tools

The `jobagent watch` commands need no AI. With any other assistant, run `jobagent watch run` on a schedule (cron, Task Scheduler, or a GitHub Actions workflow in a private fork) and paste its output into the assistant to judge fit.
