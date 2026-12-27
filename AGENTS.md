# Instructions for AI coding agents

This repo is a job-search assistant for students and recent grads. If the user asks you (OpenAI Codex, Cursor, GitHub Copilot, Gemini CLI or any other agent) to find jobs, tailor a resume, or help with applications, follow the workflows in:

- [`skills/job-digest/SKILL.md`](skills/job-digest/SKILL.md): build a ranked digest of new postings. Read-only.
- [`skills/job-application/SKILL.md`](skills/job-application/SKILL.md): tailor the resume, fill the form, pause for review, log it.
- [`skills/company-watch/SKILL.md`](skills/company-watch/SKILL.md): watch companies the user names and report only their new roles that fit.

They were written for Claude Code, but nothing in them is Claude-specific except tool names. Use your own equivalents for shell, web fetch and browser. Where a step needs a capability you don't have, such as driving the user's browser, do the rest and hand that step to the user. For example, give them the tailored resume and copy-paste answers for the form.

## Rules that always apply

- The user picks every job. Never apply to, submit, or send anything they didn't approve.
- Never add a skill, project, title, employer or number to the resume that isn't in the user's own files. Only reword, reorder and emphasize.
- Work authorization and sponsorship answers come from `config/profile.md` exactly.
- Stop and ask the user for CAPTCHAs, sign-ins, verification codes, assessments, fees and e-signatures.
- Personal files (`config/profile.md`, `config/background.md`, `config/screen.md`, `config/jobagent.toml`, `applications.csv`, `output/`) are git-ignored. Never commit them.

## Useful commands

```bash
pip install -e ".[dev]"          # add [openai], [gemini] or [claude] for AI features
jobagent digest --format md      # rule-based digest; add --ai to re-rank with [ai] in jobagent.toml
jobagent tailor --resume resumes/base.md --job <link or .txt> --company "Acme"
jobagent watch add "Company"     # or a job link; then: jobagent watch run
jobagent followups --format md
pytest && ruff check . && ruff format --check .
```
