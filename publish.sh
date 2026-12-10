#!/bin/zsh
# Daily refresh (launchd com.justin.nbatracker.publish): rebuild history and dashboard data,
# then publish to GitHub Pages. Pushes only docs/ and the two public data files, never data/log.
cd "$(dirname "$0")" || exit 1
mkdir -p data/logs
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
LOG="data/logs/publish-$(date +%Y-%m-%d).log"

abort() { echo "ABORT: $1; nothing published"; exit 1; }

{
  echo "== $(date -u +%FT%TZ) refresh"
  before=$(git show HEAD:data/games.csv 2>/dev/null | wc -l)
  .venv/bin/python -m tracker.collect || abort "collect failed"
  after=$(wc -l < data/games.csv)
  [ "$after" -ge "$before" ] || abort "game count fell from $before to $after"
  .venv/bin/python -m tracker.analyze > /dev/null || abort "analyze failed"
  .venv/bin/python -m tracker.report || abort "report failed"
  .venv/bin/python -m unittest tests.test_logger tests.test_report 2>&1 | tail -1 | grep -q "^OK" || abort "tests failed"

  git add docs data/games.csv data/step1_report.md
  if git diff --cached --quiet; then echo "no changes"; exit 0; fi
  git commit -q -m "chore: daily data refresh" || abort "commit failed"
  git -c credential.helper= -c "credential.helper=!gh auth git-credential" push -q origin main \
    && echo "pushed" || abort "push failed"
} >> "$LOG" 2>&1
