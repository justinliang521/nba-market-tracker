"""Builds site/data.js for the static dashboard from the CSV logs.

Run: python -m tracker.report

Step 1 (Kalshi calibration) comes from data/games.csv. The forward comparison (Kalshi vs
sportsbooks) comes from data/snapshots.csv joined to data/results.csv. The comparison is
only marked `ready` once MIN_GAMES_FOR_COMPARISON games have results, because below that
a difference in score is noise. The Brier difference is paired (same games, same outcome).
"""
import datetime as dt
import json
import math
from pathlib import Path

from tracker.analyze import (Z95, by_season, by_stage, favorite_view, load_games, mean, scores,
                             select, std_err)
from tracker.snapshot import RESULTS, SNAPSHOTS, read_csv

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "docs"  # GitHub Pages serves this folder
MIN_GAMES_FOR_COMPARISON = 30
RECENT_GAMES = 15
# Per-game sportsbook prices stay off the public page until SportsGameOdds' terms are confirmed
# to allow showing them; the aggregate scores are derived analysis and are fine.
SHOW_PER_GAME_BOOK_PRICES = False
COMPARISON_STAGE = "pre"


def clean(value):
    """JSON has no NaN/inf: turn them into null, recursively."""
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    return value


def forward_rows(snapshots: list[dict], results: list[dict], stage: str = COMPARISON_STAGE) -> list[dict]:
    outcomes = {r["game_key"]: int(r["home_win"]) for r in results}
    rows = []
    for snap in snapshots:
        if snap["stage"] != stage or not snap["b_fair_home"]:
            continue
        rows.append({"key": snap["game_key"], "day": snap["game_key"].split(":")[0],
                     "away": snap["away"], "home": snap["home"], "tip": snap["tip_utc"],
                     "kalshi": float(snap["k_mid"]), "books": float(snap["b_fair_home"]),
                     "y": outcomes.get(snap["game_key"])})
    return rows


def comparison(rows: list[dict]) -> dict:
    """Scores for games that have a result. Verdict fields appear only when `ready`."""
    done = [r for r in rows if r["y"] is not None]
    summary = {"n": len(done), "ready": len(done) >= MIN_GAMES_FOR_COMPARISON,
               "min_games": MIN_GAMES_FOR_COMPARISON}
    if not done:
        return summary
    k_err = [(r["kalshi"] - r["y"]) ** 2 for r in done]
    b_err = [(r["books"] - r["y"]) ** 2 for r in done]
    summary |= {"kalshi_brier": mean(k_err), "books_brier": mean(b_err),
                "mean_abs_gap": mean([abs(r["kalshi"] - r["books"]) for r in done])}
    if len(done) >= 2:
        diffs = [k - b for k, b in zip(k_err, b_err)]  # positive: books were closer
        summary |= {"paired_diff": mean(diffs), "paired_diff_ci": Z95 * std_err(diffs)}
    return summary


def recent_games(rows: list[dict]) -> list[dict]:
    latest = sorted(rows, key=lambda r: r["tip"], reverse=True)[:RECENT_GAMES]
    return [{"day": r["day"], "away": r["away"], "home": r["home"], "kalshi": r["kalshi"],
             "books": r["books"], "gap": round(r["kalshi"] - r["books"], 4), "home_won": r["y"]}
            for r in latest]


def step1_block() -> dict:
    kept, counts = select(load_games())
    bins = [{"bin": b["bin"], "n": b["n"], "mean_price": b["mean_price"], "win_rate": b["win_rate"],
             "lo": b["ci"][0], "hi": b["ci"][1]} for b in favorite_view(kept)]
    return {"counts": counts, "scores": scores(kept), "bins": bins,
            "stages": by_stage(kept), "seasons": by_season(kept)}


def build() -> dict:
    rows = forward_rows(read_csv(SNAPSHOTS), read_csv(RESULTS))
    recent = recent_games(rows) if SHOW_PER_GAME_BOOK_PRICES else []
    forward = comparison(rows) | {"logged_games": len(rows), "recent": recent}
    return clean({"generated_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                  "step1": step1_block(), "forward": forward})


def main() -> None:
    SITE.mkdir(exist_ok=True)
    payload = json.dumps(build(), indent=1)
    (SITE / "data.js").write_text(f"window.TRACKER_DATA = {payload};\n")
    print(f"wrote {SITE / 'data.js'} ({len(payload)} bytes)")


if __name__ == "__main__":
    main()
