#!/usr/bin/env bash
# Publish this folder as a new GitHub repo. Run from inside the stationscout/ folder.
# Prereqs: git installed, and either the GitHub CLI (gh) authenticated, or an
# existing empty repo URL to push to.
set -euo pipefail

REPO_NAME="${1:-stationscout-skill}"

rm -rf .git           # clear any partial repo metadata
git init -b main
git add -A
git commit -m "Initial commit: StationScout headless test-case generator skill"

if command -v gh >/dev/null 2>&1; then
  # Creates the repo under your account and pushes (prompts for public/private).
  gh repo create "$REPO_NAME" --source=. --push --private
  echo "Done. Repo created and pushed via gh."
else
  cat <<TXT
git is ready and committed locally.
Install GitHub CLI (https://cli.github.com) and re-run, OR push manually:

  git remote add origin git@github.com:<your-user-or-org>/$REPO_NAME.git
  git push -u origin main
TXT
fi
