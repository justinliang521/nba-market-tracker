"""Step 1 analysis: how well calibrated are Kalshi's NBA game prices ~30 min before tip-off?

Run: python3 -m tracker.analyze   (reads data/games.csv, writes data/step1_report.md)

Scores the home-team midpoint price against who actually won. Regular season only,
and only snapshots that are recent (<= MAX_MINUTES_BEFORE_TIP) with a tight spread
(<= MAX_SPREAD). Every number is shown with its sample size, because ~400 games is
enough to see big problems but not to rank two good forecasters.
"""
import csv
import math
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
# ESPN season types that count as competitive games, in display order. Preseason ("1") is excluded.
SEGMENTS = {"2": "Regular season", "5": "Play-in", "3": "Playoffs"}
MAX_MINUTES_BEFORE_TIP = 60
MAX_SPREAD = 0.10
Z95 = 1.96
LOG_EPS = 0.01
FAVORITE_BINS = [(0.5, 0.6), (0.6, 0.7), (0.7, 0.8), (0.8, 0.9), (0.9, 1.0001)]


def load_games() -> list[dict]:
    with open(DATA / "games.csv", newline="") as handle:
        rows = list(csv.DictReader(handle))
    return [{**r, "p": float(r["p_home_mid"]), "y": int(r["home_win_kalshi"]),
             "spread": float(r["spread"]), "minutes": float(r["minutes_before_tip"])}
            for r in rows]


def select(games: list[dict]) -> tuple[list[dict], dict[str, int]]:
    competitive = [g for g in games if g["season_type"] in SEGMENTS]
    stale = [g for g in competitive if g["minutes"] > MAX_MINUTES_BEFORE_TIP]
    wide = [g for g in competitive if g["spread"] > MAX_SPREAD]
    kept = [g for g in competitive if g["minutes"] <= MAX_MINUTES_BEFORE_TIP and g["spread"] <= MAX_SPREAD]
    counts = {"all_priced": len(games), "competitive": len(competitive),
              "dropped_stale": len(stale), "dropped_wide_spread": len(wide), "kept": len(kept)}
    return kept, counts


def breakdown(games: list[dict], label_of, order: list[str]) -> list[dict]:
    """Scores per group (stage or season), skipping groups too small to score."""
    rows = []
    for label in order:
        group = [g for g in games if label_of(g) == label]
        if len(group) < 2:
            continue
        s = scores(group)
        rows.append({"label": label, "n": s["n"], "brier": s["brier"], "brier_se": s["brier_se"],
                     "home_win_rate": s["home_win_rate"], "mean_price": s["mean_price"]})
    return rows


def by_stage(games: list[dict]) -> list[dict]:
    return breakdown(games, lambda g: SEGMENTS[g["season_type"]], list(SEGMENTS.values()))


def by_season(games: list[dict]) -> list[dict]:
    return breakdown(games, lambda g: g["season"], sorted({g["season"] for g in games}))


def mean(values: list[float]) -> float:
    return sum(values) / len(values)


def std_err(values: list[float]) -> float:
    m = mean(values)
    return math.sqrt(sum((v - m) ** 2 for v in values) / (len(values) - 1)) / math.sqrt(len(values))


def wilson(wins: int, n: int) -> tuple[float, float]:
    """95% Wilson score interval for a win rate."""
    if n == 0:
        return (0.0, 0.0)
    p = wins / n
    denom = 1 + Z95 ** 2 / n
    centre = (p + Z95 ** 2 / (2 * n)) / denom
    half = Z95 * math.sqrt(p * (1 - p) / n + Z95 ** 2 / (4 * n ** 2)) / denom
    return (centre - half, centre + half)


def scores(games: list[dict]) -> dict[str, float]:
    brier = [(g["p"] - g["y"]) ** 2 for g in games]
    base = mean([g["y"] for g in games])
    base_brier = [(base - g["y"]) ** 2 for g in games]
    coin = [(0.5 - g["y"]) ** 2 for g in games]
    logloss = [-math.log(max(LOG_EPS, g["p"] if g["y"] else 1 - g["p"])) for g in games]
    return {"n": len(games), "home_win_rate": base, "mean_price": mean([g["p"] for g in games]),
            "brier": mean(brier), "brier_se": std_err(brier), "brier_coin_flip": mean(coin),
            "brier_home_base_rate": mean(base_brier), "log_loss": mean(logloss)}


def favorite_view(games: list[dict]) -> list[dict]:
    """Fold each game to its favorite (price >= 0.5) so home and away pool together."""
    folded = [{"p": max(g["p"], 1 - g["p"]), "won": int((g["p"] >= 0.5) == bool(g["y"]))} for g in games]
    table = []
    for low, high in FAVORITE_BINS:
        group = [f for f in folded if low <= f["p"] < high]
        wins = sum(f["won"] for f in group)
        lo, hi = wilson(wins, len(group))
        table.append({"bin": f"{low:.0%}-{min(high, 1):.0%}", "n": len(group),
                      "mean_price": mean([f["p"] for f in group]) if group else float("nan"),
                      "win_rate": wins / len(group) if group else float("nan"), "ci": (lo, hi)})
    return table


def render_breakdown(title: str, rows: list[dict]) -> list[str]:
    lines = ["", f"## {title}", "", "| Group | Games | Brier | Home won | Avg home price |", "|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['label']} | {r['n']} | {r['brier']:.4f} (+/- {Z95 * r['brier_se']:.3f}) | "
                     f"{r['home_win_rate']:.1%} | {r['mean_price']:.1%} |")
    return lines


def render(counts: dict[str, int], s: dict[str, float], table: list[dict],
           stages: list[dict] | None = None, seasons: list[dict] | None = None) -> str:
    diff = s["brier_coin_flip"] - s["brier"]
    lines = [
        "# Step 1: Kalshi NBA game-winner calibration (~30 min before tip-off)", "",
        f"Games: {counts['kept']} kept of {counts['competitive']} regular-season, play-in and playoff games "
        f"({counts['dropped_stale']} dropped for stale snapshot, {counts['dropped_wide_spread']} for spread > {MAX_SPREAD}).", "",
        f"- Home team won {s['home_win_rate']:.1%}; Kalshi's average home price was {s['mean_price']:.1%}.",
        f"- Brier score {s['brier']:.4f} (+/- {Z95 * s['brier_se']:.4f} at 95%), lower is better. "
        f"Coin flip scores {s['brier_coin_flip']:.4f}; always guessing the home base rate scores {s['brier_home_base_rate']:.4f}.",
        f"- Beats a coin flip by {diff:.4f} Brier points. Log loss {s['log_loss']:.4f} (coin flip 0.6931).", "",
        "## Does the favorite win as often as its price says?", "",
        "| Favorite price | Games | Mean price | Actual win rate | 95% interval |",
        "|---|---|---|---|---|"]
    for row in table:
        lines.append(f"| {row['bin']} | {row['n']} | {row['mean_price']:.3f} | {row['win_rate']:.3f} | "
                     f"[{row['ci'][0]:.2f}, {row['ci'][1]:.2f}] |")
    lines += ["", "A bin is consistent with good calibration when its mean price sits inside the interval. "
              "Small bins have wide intervals: read this as 'no big miscalibration', "
              "not as proof of a precise edge either way."]
    lines += render_breakdown("By stage", stages) if stages else []
    lines += render_breakdown("By season", seasons) if seasons else []
    return "\n".join(lines) + "\n"


def main() -> None:
    kept, counts = select(load_games())
    report = render(counts, scores(kept), favorite_view(kept), by_stage(kept), by_season(kept))
    (DATA / "step1_report.md").write_text(report)
    print(report)


if __name__ == "__main__":
    main()
