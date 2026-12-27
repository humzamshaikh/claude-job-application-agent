# Using it with ChatGPT, Gemini or another AI

Claude Code gets the whole workflow, including filling in forms in your browser. Everything else works with whichever AI you already use.

| | Claude Code | ChatGPT, Gemini, Copilot | `jobagent` with an API key or local model |
|---|---|---|---|
| Daily digest of new roles | Yes | Paste `jobagent digest` output | Yes (`digest`, plus `--ai` ranking) |
| Ranking with reasons | Yes | Yes | Yes |
| Tailored resume | Yes | Yes | Yes (`tailor`) |
| Form answers | Filled in for you | Copy and paste | Copy and paste (`kit.md`) |
| Fills the application form | Yes, pauses for your review | ChatGPT agent mode can try. Review every field. | No |
| Watch named companies for new roles | Yes, on a weekday schedule | Paste `jobagent watch run` output | Yes (`watch add`, `watch run`; no AI needed) |
| Follow-ups and weekly summary | Yes | Paste your tracker | Yes (`followups`, `weekly`) |

The rules are the same everywhere: **you pick every job, nothing is submitted without you, and nothing is added to your resume that you don't have.**

## First, the shared part (5 minutes)

```bash
git clone https://github.com/humzamshaikh/claude-job-application-agent.git
cd claude-job-application-agent
./install.sh --no-claude             # leave off --no-claude if you also use Claude Code
jobagent init --resume path/to/your_resume.md
```

This gives you `config/profile.md` (contact info and standing answers), `config/background.md` (fill this in: skills, experience, projects) and `config/jobagent.toml` (what you're looking for). Keep a Markdown copy of your resume, for example `resumes/base.md`.

Each morning, `jobagent digest --format md` prints the new roles that fit you. That part needs no AI.

## ChatGPT

**Custom GPT (ChatGPT Plus or higher):**
1. Explore GPTs, then Create, then Configure.
2. Name it something like "Job assistant", and paste [`prompts/job-assistant.md`](../prompts/job-assistant.md) into **Instructions**.
3. Under **Knowledge**, upload `config/background.md`, `config/profile.md` and your resume. They're only visible to you unless you share the GPT. Keep it set to "Only me".
4. Save. Then paste your digest and say "rank these", or paste a posting and say "application kit".

**Free plan:** create a **Project**, paste the same instructions into the project instructions, and add the same files. Or paste [`prompts/tailor-resume.md`](../prompts/tailor-resume.md) into a new chat each time.

**Agent mode** (where available) can open a posting and try to fill the form. Treat it like an intern. Tell it to stop on the final page, then check every field yourself before you submit.

## Gemini

1. In the Gemini app, open **Gems**, then **New Gem**.
2. Paste [`prompts/job-assistant.md`](../prompts/job-assistant.md) into the instructions.
3. Add `config/background.md`, `config/profile.md` and your resume as knowledge files.
4. Save. Use it the same way: "rank these", "application kit for this posting", "follow-ups".

## Microsoft Copilot, Perplexity and others

Anything with a custom-instructions box or a project space takes [`prompts/job-assistant.md`](../prompts/job-assistant.md). Without one, paste [`prompts/tailor-resume.md`](../prompts/tailor-resume.md) or [`prompts/rank-digest.md`](../prompts/rank-digest.md) into a chat.

## Coding agents: Codex, Cursor, Copilot agent, Gemini CLI

Open this repo in the agent. It reads [`AGENTS.md`](../AGENTS.md), which points it at the same workflows the Claude skills use. Ask it to "run the job digest" or "tailor my resume for this posting". Agents that can't drive your browser will hand you the resume and answers to paste.

## `jobagent` with your own API key

Run the AI steps from the command line with OpenAI, Gemini, Claude, or a free local model. Add this to `config/jobagent.toml`:

```toml
[ai]
provider = "openai"     # or "gemini", "claude", "ollama"
model = ""              # blank picks a sensible default
```

Install the matching extra and set your key. Keys are read from the environment and never written to a file.

| Provider | Install | Key |
|---|---|---|
| OpenAI | `pip install -e ".[openai]"` | `export OPENAI_API_KEY=...` from platform.openai.com |
| Gemini | `pip install -e ".[gemini]"` | `export GEMINI_API_KEY=...` from Google AI Studio |
| Claude | `pip install -e ".[claude]"` | `ant auth login`, or `export ANTHROPIC_API_KEY=...` |
| Ollama (local, free) | install [Ollama](https://ollama.com), then `ollama pull llama3.2` | none. Nothing leaves your computer. |

API use is billed by the provider separately from a ChatGPT, Gemini or Claude subscription. A digest ranking or one tailored resume usually costs a few cents. Ollama is free but slower, and smaller models write weaker resumes.

Then:

```bash
jobagent ai check                    # one-word test that your key and model work
jobagent digest --format md --ai     # re-rank the top roles with reasons and gaps
jobagent tailor --resume resumes/base.md --job https://example.com/jobs/123 \
  --company "Acme" --role "Software Engineer, New Grad" \
  --question "Why do you want to work at Acme?"
```

`tailor` writes three files to `output/acme/`:

- `resume.md`: the tailored resume.
- `resume.html`: open it in a browser, choose Print, then Save as PDF.
- `kit.md`: answers to paste into the form, gaps to prepare for, what changed, and your standing answers.

`tailor` also compares the new resume with your original. If a skill name from the posting or a new number turns up that wasn't in your resume, it lists it under "Check these" so you can delete it. If the posting's page loads with JavaScript and comes back empty, save the posting text to a `.txt` file and pass that instead.
