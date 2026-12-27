#!/usr/bin/env bash
# Quick start: installs the skills and creates your private config files.
# Usage: ./install.sh              (installs the Claude skills to ~/.claude/skills)
#        ./install.sh --project    (installs them to ./.claude/skills in the current directory)
#        ./install.sh --no-claude  (no Claude Code: skip the skills; see docs/other-ai-tools.md)
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILLS_DIR="$HOME/.claude/skills"
CLAUDE=1
for arg in "$@"; do
  case "$arg" in
    --project) SKILLS_DIR="$PWD/.claude/skills" ;;
    --no-claude) CLAUDE=0 ;;
    *) echo "Unknown option: $arg" >&2; exit 1 ;;
  esac
done

if [[ $CLAUDE == 1 ]]; then
  echo "Installing skills to $SKILLS_DIR"
  mkdir -p "$SKILLS_DIR"
  for skill in job-digest job-application company-watch; do
    if [[ -d "$SKILLS_DIR/$skill" ]]; then
      echo "  $skill already exists; skipping (delete it first to reinstall)"
    else
      cp -R "$REPO_DIR/skills/$skill" "$SKILLS_DIR/$skill"
      echo "  installed $skill"
    fi
  done
fi

echo "Creating config files (existing ones are kept)"
for name in background screen; do
  target="$REPO_DIR/config/$name.md"
  if [[ -f "$target" ]]; then
    echo "  config/$name.md already exists; keeping it"
  else
    cp "$REPO_DIR/config/$name.example.md" "$target"
    echo "  created config/$name.md"
  fi
done

if [[ -f "$REPO_DIR/config/jobagent.toml" ]]; then
  echo "  config/jobagent.toml already exists; keeping it"
else
  cp "$REPO_DIR/config/jobagent.example.toml" "$REPO_DIR/config/jobagent.toml"
  echo "  created config/jobagent.toml"
fi

if command -v python3 >/dev/null && python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
  echo "Installing the jobagent CLI (pip install -e .)"
  python3 -m pip install --quiet -e "$REPO_DIR" && echo "  installed: try 'jobagent --help'"
else
  echo "Python 3.11+ not found; skipping the jobagent CLI (the skills still work without it)"
fi

if [[ ! -f "$REPO_DIR/applications.csv" ]]; then
  cp "$REPO_DIR/examples/applications.example.csv" "$REPO_DIR/applications.csv"
  echo "Created applications.csv (CSV tracker; use it or point profile.md at Notion)"
fi

if [[ $CLAUDE == 0 ]]; then
  cat <<MSG

Using ChatGPT, Gemini or another AI? Paste prompts/job-assistant.md into a Custom GPT or Gem,
or set [ai] in config/jobagent.toml for 'jobagent tailor'. Steps: docs/other-ai-tools.md
MSG
elif [[ -d "$SKILLS_DIR/resume-tailoring" ]]; then
  echo "resume-tailoring skill found"
else
  cat <<MSG

Next: install the resume-tailoring skill (third-party, MIT):
  git clone https://github.com/varunr89/resume-tailoring-skill.git "$SKILLS_DIR/resume-tailoring"
MSG
fi

cat <<MSG

Then:
  1. Run 'jobagent init --resume <your resume.md>' for a guided profile setup
     (or copy config/profile.example.md to config/profile.md and edit it)
  2. Fill in config/background.md; adjust config/jobagent.toml (role types, watchlist,
     locations) and, optionally, config/screen.md
  3. Put your base resume (Markdown) in a folder and set its path in profile.md
  4. Try it: jobagent digest --format md, or ask your AI to "run the job digest"
  5. Optional: schedule the digest for weekday mornings (see README)
MSG
