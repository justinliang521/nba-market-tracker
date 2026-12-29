# Step 1: Kalshi NBA game-winner calibration (~30 min before tip-off)

Games: 1871 kept of 1871 regular-season, play-in and playoff games (0 dropped for stale snapshot, 0 for spread > 0.1).

- Home team won 54.4%; Kalshi's average home price was 55.3%.
- Brier score 0.2011 (+/- 0.0081 at 95%), lower is better. Coin flip scores 0.2500; always guessing the home base rate scores 0.2481.
- Beats a coin flip by 0.0489 Brier points. Log loss 0.5852 (coin flip 0.6931).

## Does the favorite win as often as its price says?

| Favorite price | Games | Mean price | Actual win rate | 95% interval |
|---|---|---|---|---|
| 50%-60% | 520 | 0.552 | 0.523 | [0.48, 0.57] |
| 60%-70% | 530 | 0.648 | 0.640 | [0.60, 0.68] |
| 70%-80% | 431 | 0.750 | 0.740 | [0.70, 0.78] |
| 80%-90% | 313 | 0.847 | 0.840 | [0.80, 0.88] |
| 90%-100% | 77 | 0.925 | 0.974 | [0.91, 0.99] |

A bin is consistent with good calibration when its mean price sits inside the interval. Small bins have wide intervals: read this as 'no big miscalibration', not as proof of a precise edge either way.

## By stage

| Group | Games | Brier | Home won | Avg home price |
|---|---|---|---|---|
| Regular season | 1698 | 0.1979 (+/- 0.008) | 54.2% | 54.9% |
| Play-in | 12 | 0.2401 (+/- 0.078) | 58.3% | 60.4% |
| Playoffs | 161 | 0.2325 (+/- 0.029) | 55.9% | 59.2% |

## By season

| Group | Games | Brier | Home won | Avg home price |
|---|---|---|---|---|
| 2024-25 | 86 | 0.2299 (+/- 0.039) | 55.8% | 59.8% |
| 2025-26 | 1316 | 0.1972 (+/- 0.010) | 55.5% | 55.4% |
| 2026-27 | 469 | 0.2068 (+/- 0.015) | 50.7% | 54.2% |
