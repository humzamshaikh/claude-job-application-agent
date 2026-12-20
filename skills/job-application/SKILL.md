---
name: job-application
description: Apply to jobs the user picked. For each one, read the posting, tailor the resume from the user's real experience, fill the application in the user's browser, pause for human review before submitting, and log the result. Use when the user says something like "do my job apps" and names jobs by digest number or link.
---

# Job application

The user decides which jobs to apply to. This skill does the tedious part: tailoring the resume, filling the form, and logging what was submitted. **Never apply to a job the user didn't pick.**

## Inputs

- `config/profile.md`: contact info, education, and standing answers for common form questions.
- The user's resume library (a folder of base resumes in Markdown).
- A tracker for submitted applications (the reference setup uses a Notion database; see "Log it").

## How a run starts

1. The user names jobs, usually by number from that day's digest, or pastes links.
2. If they give numbers, find that day's digest and match each number to its job and link.
3. If any job is unclear, ask **once** before starting.
4. Make a task list with one item per job so the user can follow progress.

## For each job

### 1. Read the posting

Open the link and pull out the full job description, title, location, and whether it is new grad or an internship. If an internship requires returning to school afterward and the user is graduating, flag it before applying.

### 2. Tailor the resume

Use the [resume-tailoring skill](https://github.com/varunr89/resume-tailoring-skill) (third-party, MIT; see `THIRD_PARTY.md`).

- Start from the base resume in the library.
- Save MD, DOCX, PDF and the report into a new folder named after the company.
- Skip the optional experience-discovery questions unless a big gap comes up; collect those questions for the user.
- **Only reword, reorder and emphasize real experience. Never add a skill, project, title or result the user doesn't have.**

Build tip: generate the PDF with built-in PDF fonts (for example reportlab's Times-Roman / Times-Bold) so it stays around 6 KB. A file that small can be attached to a form's file input from page JavaScript (a `DataTransfer` object) when the browser tool has no native upload.

### 3. Fill in the application

Use the user's own browser, where they are already signed in.

- Contact info and education come from the resume and `profile.md`.
- Upload the tailored PDF.
- Short written questions ("Why this company?"): brief, honest answers from the user's real background, under 100 words unless the form asks for more.
- **New questions:** if a required question isn't covered by `profile.md`, collect it for the user (see "Stop and ask"). Once they answer, save it with `jobagent profile learn --question "..." --answer "..."` (or add a `- Q: … | A: …` line under `## Learned answers` by hand) so they're never asked twice. Check `## Learned answers` before asking.
- **Work authorization and sponsorship:** answer exactly from `profile.md` (for example "Will you now or in the future require sponsorship?"). Never soften or guess these answers. If the posting says it can't sponsor and the user needs sponsorship, stop and tell them instead of applying.
- Voluntary demographic questions: use the user's answers in `profile.md`, or "Decline to self-identify" if none are given.

See `docs/portal-notes.md` for how specific applicant tracking systems behave.

### 4. Submit or pause

`profile.md` sets the submit mode:

- **REVIEW FIRST** (default): fill everything, stop on the final review page, tell the user what's on it, and submit only after their "yes" for that job.
- **AUTO SUBMIT:** submit once every field is filled and checked.

### 5. Log it

Add a row to the tracker, **only for jobs actually submitted**. The tracker can be a CSV file (default; `jobagent log --company … --role … --source …`), a Google Sheet (`backend = "gsheets"` in `jobagent.toml`, or the Google Sheets connector), or a Notion database. Use these fields:

| Field | Value |
|---|---|
| Company | Company name |
| Role | Role title |
| Type | New Grad or Internship |
| Location | Reuse an existing option where one fits |
| Job Link | Posting URL |
| Date Applied | Today |
| Status | Applied |
| Notes | Resume file name, plus anything unusual |
| Contact | Recruiter or hiring-manager email if the posting or confirmation gives one, else blank |
| Next Step | Blank (used for follow-ups) |
| Next Step Date | Blank |
| Source | Where the role came from (simplify, hn, yc, greenhouse, lever, ashby…); powers the weekly summary |

## Recording follow-ups

When the user says they sent a follow-up (for example "sent F1, F3" after a digest), run `jobagent followed-up "<Company>"` or update each matching row: Next Step = `Followed up`, Next Step Date = today. When they report a reply, set Status (OA, Recruiter Screen, Interviewing, Rejected, Offer) and clear Next Step if nothing is pending. Never send follow-ups yourself.

## Stop and ask the user when

- There is a CAPTCHA or "verify you're human" check.
- The site needs a new account, a password, or an email/SMS verification code.
- A required question isn't covered by the resume or standing answers.
- The application asks for more than a standard form: an assessment, a video, a fee, an e-signature or arbitration agreement.
- The posting is closed, or the role clearly doesn't match what the user picked.

Collect these stops and ask about them together. Skip a blocked job, move on to the next, and come back to it.

## When a run ends

Send one short summary: each job submitted, each job skipped and why, and anything still waiting on the user.
