#!/bin/zsh
# Forward logger entry point, started every 10 minutes by launchd (com.justin.nbatracker).
cd /Users/justin/nba-market-tracker || exit 1
mkdir -p data/logs
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
LOG="data/logs/run-$(date +%Y-%m-%d).log"

/usr/bin/caffeinate -i .venv/bin/python -m tracker.snapshot >> "$LOG" 2>&1
