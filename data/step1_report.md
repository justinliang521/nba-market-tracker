# Step 1: Kalshi NBA game-winner calibration (~30 min before tip-off)

Games: 1772 kept of 1772 regular-season, play-in and playoff games (0 dropped for stale snapshot, 0 for spread > 0.1).

- Home team won 54.6%; Kalshi's average home price was 55.3%.
- Brier score 0.2002 (+/- 0.0083 at 95%), lower is better. Coin flip scores 0.2500; always guessing the home base rate scores 0.2479.
- Beats a coin flip by 0.0498 Brier points. Log loss 0.5828 (coin flip 0.6931).

## Does the favorite win as often as its price says?

| Favorite price | Games | Mean price | Actual win rate | 95% interval |
|---|---|---|---|---|
| 50%-60% | 490 | 0.552 | 0.514 | [0.47, 0.56] |
| 60%-70% | 503 | 0.649 | 0.642 | [0.60, 0.68] |
| 70%-80% | 403 | 0.750 | 0.744 | [0.70, 0.78] |
| 80%-90% | 300 | 0.847 | 0.837 | [0.79, 0.87] |
| 90%-100% | 76 | 0.925 | 0.987 | [0.93, 1.00] |

A bin is consistent with good calibration when its mean price sits inside the interval. Small bins have wide intervals: read this as 'no big miscalibration', not as proof of a precise edge either way.

## By stage

| Group | Games | Brier | Home won | Avg home price |
|---|---|---|---|---|
| Regular season | 1599 | 0.1966 (+/- 0.009) | 54.5% | 54.9% |
| Play-in | 12 | 0.2401 (+/- 0.078) | 58.3% | 60.4% |
| Playoffs | 161 | 0.2325 (+/- 0.029) | 55.9% | 59.2% |

## By season

| Group | Games | Brier | Home won | Avg home price |
|---|---|---|---|---|
| 2024-25 | 86 | 0.2299 (+/- 0.039) | 55.8% | 59.8% |
| 2025-26 | 1316 | 0.1972 (+/- 0.010) | 55.5% | 55.4% |
| 2026-27 | 370 | 0.2040 (+/- 0.017) | 51.1% | 54.0% |
