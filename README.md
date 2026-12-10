# Is Kalshi's NBA market well calibrated?

A small measurement project: when Kalshi prices an NBA team at 70% to win, does that team win about 70% of the time, and how do those prices compare with the sportsbooks on the same games?

**Live page:** https://justinliang521.github.io/nba-market-tracker/

This is measurement, not betting advice. It makes no claim that anyone could profit from these prices.

## What it found so far

1,744 regular-season, play-in and playoff games from April 2025 to December 2026 (the 2024-25 playoffs, all of 2025-26, and this season so far), using Kalshi's price for the home team about 30 minutes before tip-off:

| | Result |
|---|---|
| Brier score (lower is better) | **0.2000** (95% range ±0.008); a coin flip scores 0.25 |
| Log loss | 0.582; a coin flip scores 0.693 |
| Home team won | 54.7%; Kalshi's average home price was 55.4% |
| Favorites priced 60-70% / 70-80% / 80-90% | won 63.9% / 74.4% / 83.7% (priced 64.9% / 75.0% / 84.7%) |
| Favorites priced 90%+ | won 98.7% (75 of 76), priced 92.5% |

Prices track results closely across most of the range. The one exception is the heaviest favorites: 90%+ favorites won more often than their price implies, and that group's 95% range just misses the price. Five price groups were checked, the group has 76 games, and the check ignores fees and how much could actually be traded, so I read it as a hint worth watching, not a finding.

Playoff games score worse on Brier than regular-season games (0.2325 vs 0.1963), but playoff games are closer matchups, so that alone does not show worse prices.

The second question, Kalshi vs the sportsbooks, is still collecting data. A forward logger records both prices for every game and the result afterwards. The page shows no comparison until 30 games have results, and then reports a paired difference in Brier score with its margin of error. A season is a small sample for ranking two good forecasters, so "no detectable difference" is a likely and honest outcome.

## How it works

1. `tracker/collect.py` pulls every settled Kalshi NBA game market (live listing plus Kalshi's historical archive for older games), finds each game's tip-off time and winner from ESPN's public scoreboard, and records Kalshi's bid/ask midpoint from the last one-minute candle at least 30 minutes before tip-off.
2. `tracker/analyze.py` scores those prices: Brier score, log loss, and a calibration table with Wilson 95% intervals (favorites only, so home and away games pool).
3. `tracker/snapshot.py` runs every 10 minutes (launchd on macOS). About 3 hours before each game, and again about 30 minutes before, it logs Kalshi's quote and the sportsbooks' vig-removed consensus, then records the final result. Sportsbook lines older than 20 minutes are skipped.
4. `tracker/report.py` builds `docs/data.js`, which the static page `docs/index.html` renders.

## Run it

```
python3 -m venv .venv && .venv/bin/pip install certifi
.venv/bin/python -m tracker.collect     # history from Kalshi + ESPN (no keys needed)
.venv/bin/python -m tracker.analyze     # writes data/step1_report.md
.venv/bin/python -m unittest tests.test_logger tests.test_report
```

Kalshi's market data and ESPN's scoreboard need no key. The forward logger also needs a SportsGameOdds API key, read from a `.env` file (path via `NBA_TRACKER_ENV`). Nothing in this repo places orders or touches an account.

## Limits

- Prices are midpoints, not fills. Kalshi's spread was 1-2 cents on these games, and fees are not modeled.
- Kalshi's NBA game markets begin in April 2025, so history is the 2024-25 playoffs, 2025-26, and this season so far. Preseason games are excluded.
- One snapshot time (30 minutes before tip-off). In-game prices are not studied.
- Four January 2026 games could not be matched to ESPN's schedule and are left out; two preseason games where Kalshi's and ESPN's winners disagree are excluded with the rest of the preseason.
- The raw forward logs come from a sportsbook data feed whose terms I have not confirmed allow republishing, so they are kept out of this repository. The page shows aggregate scores only.
- Fewer than two seasons of data. Treat every number here as a measurement with a margin, not a verdict.
- The page refreshes itself once a day (a scheduled job rebuilds the data and pushes it to this repo's `docs/` folder).

## Data sources

Kalshi public market data (series `KXNBAGAME`), ESPN public scoreboard, SportsGameOdds (forward logger only).
