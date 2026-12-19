# Contributing

Thanks for helping. This project is mostly prompts and workflow rules for Claude Code skills, so good contributions are often a clearer instruction, a new source, or a field note about a job portal.

## Ways to help

- **Add a job source.** Add a fetcher in `src/jobagent/fetchers/` (returning `Job` objects, with a test and fixture), or, for sources without a stable API, update `skills/job-digest/SKILL.md` with where to fetch it, how to filter it by date and role **in code**, and what to do when it can't be read. Prefer official APIs or public data feeds over scraping, and respect each site's terms.
- **Add portal notes.** If you learned how an applicant tracking system behaves under automation, add a row or bullet to `docs/portal-notes.md`. Describe the behavior, not a specific company's job.
- **Improve the skills.** Tighten instructions, fix ambiguous steps, or add guardrails.
- **Report a problem.** Open an issue with the template.

## Ground rules

These are the core design rules. Changes that weaken them won't be merged.

1. **The human picks every job.** The agent never applies to a job the user didn't choose.
2. **Review before submit is the default.** Auto-submit stays an opt-in switch.
3. **No fabrication.** Resume tailoring may only reword, reorder and emphasize real experience.
4. **Humans handle verification.** CAPTCHAs, sign-ins, verification codes, e-signatures and legal agreements always go back to the user. Never add code or instructions to bypass them.
5. **No personal data in the repo.** Keep real details in the git-ignored `config/*.md` files. Use placeholders and made-up examples in anything you commit.

## Making a change

1. Fork the repo and create a branch.
2. Make your change. For Python changes, install with `pip install -e ".[dev]"` and run `pytest`, `ruff check .` and `ruff format --check .` (CI runs the same). Tests use saved sample responses in `tests/fixtures/`; add a fixture rather than calling a live API. If you edit `install.sh`, check it with `bash -n install.sh` and run it in a throwaway `HOME` (for example `HOME=$(mktemp -d) ./install.sh`).
3. If you change a skill, try it in Claude Code at least once and mention what you tested in the pull request.
4. Open a pull request using the template.

## Third-party code

The resume-tailoring skill belongs to its author and isn't vendored here. Don't copy it into this repo; link to it instead.
