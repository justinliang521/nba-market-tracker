# Is Kalshi's NBA market well calibrated?

A small measurement project: when Kalshi prices an NBA team at 70% to win, does that team win about 70% of the time, and how do those prices compare with the sportsbooks on the same games?

**Live page:** https://justinliang521.github.io/nba-market-tracker/

This is measurement, not betting advice. It makes no claim that anyone could profit from these prices.

## What it found so far

342 regular-season games from this season, using Kalshi's price for the home team about 30 minutes before tip-off:

| | Result |
|---|---|
| Brier score (lower is better) | **0.2032** (95% range ±0.018); a coin flip scores 0.25 |
| Log loss | 0.590; a coin flip scores 0.693 |
| Favorites priced 60-70% / 70-80% | won 64% / 72% |
| Favorites priced 80-90% | won 90% (48 games) |

Every price group falls inside its 95% interval, so there is no sign of a large miscalibration. With 5 to 100 games per group the intervals are wide: this says "no big problem," not "perfectly calibrated."

The second question, Kalshi vs the sportsbooks, is still collecting data. A forward logger records both prices for every game and the result afterwards. The page shows no comparison until 30 games have results, and then reports a paired difference in Brier score with its margin of error. A season is a small sample for ranking two good forecasters, so "no detectable difference" is a likely and honest outcome.

## How it works

1. `tracker/collect.py` pulls every settled Kalshi NBA game market, finds each game's tip-off time and winner from ESPN's public scoreboard, and records Kalshi's bid/ask midpoint from the last one-minute candle at least 30 minutes before tip-off.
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
- Regular season only; one snapshot time (30 minutes before tip-off). In-game prices are not studied.
- The raw forward logs come from a sportsbook data feed whose terms I have not confirmed allow republishing, so they are kept out of this repository. The page shows aggregate scores only.
- One season is a small sample. Treat every number here as a measurement with a margin, not a verdict.

## Data sources

Kalshi public market data (series `KXNBAGAME`), ESPN public scoreboard, SportsGameOdds (forward logger only).
