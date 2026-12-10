# Step 1: Kalshi NBA game-winner calibration (~30 min before tip-off)

Games: 342 kept of 342 regular-season priced games (0 dropped for stale snapshot, 0 for spread > 0.1).

- Home team won 51.2%; Kalshi's average home price was 54.3%.
- Brier score 0.2032 (+/- 0.0178 at 95%), lower is better. Coin flip scores 0.2500; always guessing the home base rate scores 0.2499.
- Beats a coin flip by 0.0468 Brier points. Log loss 0.5901 (coin flip 0.6931).

## Does the favorite win as often as its price says?

| Favorite price | Games | Mean price | Actual win rate | 95% interval |
|---|---|---|---|---|
| 50%-60% | 99 | 0.553 | 0.515 | [0.42, 0.61] |
| 60%-70% | 100 | 0.642 | 0.640 | [0.54, 0.73] |
| 70%-80% | 90 | 0.747 | 0.722 | [0.62, 0.80] |
| 80%-90% | 48 | 0.849 | 0.896 | [0.78, 0.95] |
| 90%-100% | 5 | 0.913 | 1.000 | [0.57, 1.00] |

A bin is consistent with good calibration when its mean price sits inside the interval. With bins of 30-110 games the intervals are wide: read this as 'no big miscalibration', not as proof of a precise edge either way.
