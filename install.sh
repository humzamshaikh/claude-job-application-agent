#!/usr/bin/env bash
# Quick start: installs the skills and creates your private config files.
# Usage: ./install.sh            (installs to ~/.claude/skills)
#        ./install.sh --project  (installs to ./.claude/skills in the current directory)
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ "${1:-}" == "--project" ]]; then
  SKILLS_DIR="$PWD/.claude/skills"
else
  SKILLS_DIR="$HOME/.claude/skills"
fi

echo "Installing skills to $SKILLS_DIR"
mkdir -p "$SKILLS_DIR"
for skill in job-digest job-application; do
  if [[ -d "$SKILLS_DIR/$skill" ]]; then
    echo "  $skill already exists; skipping (delete it first to reinstall)"
  else
    cp -R "$REPO_DIR/skills/$skill" "$SKILLS_DIR/$skill"
    echo "  installed $skill"
  fi
done

echo "Creating config files (existing ones are kept)"
for name in profile background screen sources; do
  target="$REPO_DIR/config/$name.md"
  if [[ -f "$target" ]]; then
    echo "  config/$name.md already exists; keeping it"
  else
    cp "$REPO_DIR/config/$name.example.md" "$target"
    echo "  created config/$name.md"
  fi
done

if [[ ! -f "$REPO_DIR/applications.csv" ]]; then
  cp "$REPO_DIR/examples/applications.example.csv" "$REPO_DIR/applications.csv"
  echo "Created applications.csv (CSV tracker; use it or point profile.md at Notion)"
fi

if [[ -d "$SKILLS_DIR/resume-tailoring" ]]; then
  echo "resume-tailoring skill found"
else
  cat <<MSG

Next: install the resume-tailoring skill (third-party, MIT):
  git clone https://github.com/varunr89/resume-tailoring-skill.git "$SKILLS_DIR/resume-tailoring"
MSG
fi

cat <<MSG

Then:
  1. Fill in config/profile.md and config/background.md; adjust config/sources.md (role types,
     company watchlist) and, optionally, config/screen.md
  2. Put your base resume (Markdown) in a folder and set its path in profile.md
  3. Try it: in Claude Code, ask "run the job-digest skill"
  4. Optional: schedule the digest for weekday mornings (see README)
MSG
