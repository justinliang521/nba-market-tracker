# Step 0 findings (2026-12-10)

## Kalshi
- Series ticker for NBA game winners: `KXNBAGAME` (event e.g. `KXNBAGAME-26DEC11SASBOS`, two markets per game, one per team, `-SAS` / `-BOS`).
- Market-data reads work with NO API key: `GET https://external-api.kalshi.com/trade-api/v2/markets?series_ticker=KXNBAGAME&status=settled&limit=1000`.
- Settled: 818 markets = 409 games, close times 2026-10-04 to 2026-12-09, results split 409 yes / 409 no (consistent: one winner per game). One page, no cursor.
- Open: 60 markets (30 games), closing 2026-12-13 to 2026-12-17.
- Historical cutoff (`/historical/cutoff`): market_settled_ts = 2026-10-11. Games settled before that (preseason) are only under `/historical/markets`. The live list above does not include them.
- Prices are strings in dollars (`yes_bid_dollars`, `yes_ask_dollars`, `last_price_dollars`); `result` is "yes"/"no" once settled.
- Candlestick intervals: 1, 60, 1440 minutes. Historical endpoint max 5,000 periods per request.

## SportsGameOdds (free tier, key in ~/prop-picker/.env, never print it)
- Moneylines work: oddIDs `points-home-game-ml-home` and `points-away-game-ml-away`.
- 10 games returned in one call, each with 9 bookmakers (fanduel, draftkings, caesars, espnbet, williamhill, unibet, pointsbet, ...).
- Each odd has `bookOdds` (consensus), `fairOdds` (vig-removed, American odds), `openBookOdds`, `openFairOdds`, and `byBookmaker`.
- Gives upcoming/live games only. No free history, so the books side must be collected forward from now.

## Open points for Step 1
- Need a clean game-time snapshot price from Kalshi candlesticks (60-min) taken a fixed time before tip-off. Tip-off time is not a field on the market; use `occurrence_datetime` minus the game length or the SGO `startsAt` once matched. To check.
- Kalshi team names are city names ("San Antonio"); SGO uses short codes ("SAS"). Needs a small mapping table.
