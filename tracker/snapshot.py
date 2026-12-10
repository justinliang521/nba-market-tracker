"""Forward logger: Kalshi vs sportsbook prices for every NBA game, plus final results.

Run every 10 minutes by launchd:  python -m tracker.snapshot
Test without writing anything:    python -m tracker.snapshot --probe

For each scheduled game it records two snapshots: "early" (~3h before tip) and "pre"
(~30 min before tip). Each row holds Kalshi's home-win bid/ask and the sportsbooks'
vig-removed consensus. After games finish it records who won, then commits the two
CSVs to the local git repo (never pushed). Read-only against all feeds: no orders.
"""
import csv
import datetime as dt
import subprocess
import sys
from pathlib import Path

from tracker.feeds import (NEW_YORK, FeedError, final_games, kalshi_home_quote, load_sgo_key,
                           open_kalshi_markets, scheduled_games, sportsbook_views)

ROOT = Path(__file__).resolve().parent.parent
LOG_DIR = ROOT / "data" / "log"  # its own local-only git repo: raw sportsbook-derived rows stay private
SNAPSHOTS = LOG_DIR / "snapshots.csv"
RESULTS = LOG_DIR / "results.csv"
STAGE_WINDOWS = {"early": (140, 190), "pre": (15, 35)}  # minutes before tip, inclusive
MAX_BOOK_AGE_MIN = 20
RESULT_DELAY = dt.timedelta(hours=3)
PROBE_GAMES = 2
SNAPSHOT_FIELDS = ["game_key", "stage", "snapshot_utc", "tip_utc", "minutes_before_tip",
                   "event_ticker", "home", "away", "k_bid", "k_ask", "k_mid", "k_spread",
                   "k_volume", "b_fair_home", "b_book_home_odds", "b_open_fair_home",
                   "b_n_books", "b_freshest_update_utc"]
RESULT_FIELDS = ["game_key", "game_date", "home", "away", "home_win", "recorded_utc"]


def log(message: str) -> None:
    print(f"[{dt.datetime.now(dt.timezone.utc):%Y-%m-%d %H:%M:%S}Z] {message}", flush=True)


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, newline="") as handle:
        return list(csv.DictReader(handle))


def append_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    if not rows:
        return
    path.parent.mkdir(exist_ok=True)
    is_new = not path.exists()
    with open(path, "a", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        if is_new:
            writer.writeheader()
        writer.writerows(rows)


def minutes_until(tip: dt.datetime, now: dt.datetime) -> float:
    return (tip - now).total_seconds() / 60


def due_stages(games: list[dict], done: set[tuple[str, str]], now: dt.datetime) -> list[tuple[dict, str]]:
    due = []
    for game in games:
        minutes = minutes_until(game["tip"], now)
        for stage, (low, high) in STAGE_WINDOWS.items():
            if low <= minutes <= high and (game["key"], stage) not in done:
                due.append((game, stage))
    return due


def book_age_minutes(freshest: str | None, now: dt.datetime) -> float:
    if not freshest:
        return float("inf")
    return (now - dt.datetime.fromisoformat(freshest.replace("Z", "+00:00"))).total_seconds() / 60


def make_row(game: dict, stage: str, now: dt.datetime, quote: dict, view: dict) -> dict:
    return {
        "game_key": game["key"], "stage": stage, "snapshot_utc": now.isoformat(timespec="seconds"),
        "tip_utc": game["tip"].isoformat(), "minutes_before_tip": round(minutes_until(game["tip"], now), 1),
        "event_ticker": quote["event_ticker"], "home": game["home"], "away": game["away"],
        "k_bid": quote["bid"], "k_ask": quote["ask"], "k_mid": round((quote["bid"] + quote["ask"]) / 2, 4),
        "k_spread": round(quote["ask"] - quote["bid"], 4), "k_volume": quote["volume"],
        "b_fair_home": round(view["fair_home"], 4), "b_book_home_odds": view["book_home_odds"],
        "b_open_fair_home": None if view["open_fair_home"] is None else round(view["open_fair_home"], 4),
        "b_n_books": view["n_books"], "b_freshest_update_utc": view["freshest"],
    }


def collect_rows(due: list[tuple[dict, str]], now: dt.datetime) -> list[dict]:
    api_key = load_sgo_key()
    if api_key is None:
        log("no SportsGameOdds key found; nothing logged")
        return []
    markets = open_kalshi_markets()
    views_by_tip: dict[dt.datetime, dict] = {}
    rows = []
    for game, stage in due:
        try:
            if game["tip"] not in views_by_tip:
                views_by_tip[game["tip"]] = sportsbook_views(api_key, game["tip"])
            view = views_by_tip[game["tip"]].get((game["away"], game["home"]))
            if view is None:
                raise FeedError("no sportsbook odds for this game")
            if book_age_minutes(view["freshest"], now) > MAX_BOOK_AGE_MIN:
                raise FeedError(f"sportsbook lines older than {MAX_BOOK_AGE_MIN} min")
            rows.append(make_row(game, stage, now, kalshi_home_quote(markets, game), view))
        except (FeedError, RuntimeError) as exc:
            log(f"skip {game['key']} {stage}: {exc}")
    return rows


def pending_result_games(snapshots: list[dict], results: list[dict], now: dt.datetime) -> dict[dt.date, set[str]]:
    recorded = {r["game_key"] for r in results}
    pending: dict[dt.date, set[str]] = {}
    for row in snapshots:
        tip = dt.datetime.fromisoformat(row["tip_utc"])
        if row["game_key"] not in recorded and now - tip >= RESULT_DELAY:
            day = dt.date.fromisoformat(row["game_key"].split(":")[0])
            pending[day] = pending.get(day, set()) | {row["game_key"]}
    return pending


def collect_results(snapshots: list[dict], results: list[dict], now: dt.datetime) -> list[dict]:
    new_rows = []
    for day, keys in sorted(pending_result_games(snapshots, results, now).items()):
        try:
            finals = final_games(day)
        except RuntimeError as exc:
            log(f"results for {day}: {exc}")
            continue
        for final in finals:
            key = f"{day.isoformat()}:{final['away']}@{final['home']}"
            if key in keys:
                new_rows.append({"game_key": key, "game_date": day.isoformat(), "home": final["home"],
                                 "away": final["away"], "home_win": int(final["home_win"]),
                                 "recorded_utc": now.isoformat(timespec="seconds")})
    return new_rows


def commit_logs(snapshot_count: int, result_count: int) -> None:
    message = f"chore: log {snapshot_count} snapshots, {result_count} results"
    steps = [["git", "add", SNAPSHOTS.name, RESULTS.name], ["git", "commit", "-q", "-m", message]]
    for step in steps:
        done = subprocess.run(step, cwd=LOG_DIR, capture_output=True, text=True)
        if done.returncode != 0:
            log(f"git step failed ({step[1]}): {done.stderr.strip()[:200]}")
            return


def probe(games: list[dict], now: dt.datetime) -> None:
    upcoming = sorted((g for g in games if g["tip"] > now), key=lambda g: g["tip"])[:PROBE_GAMES]
    for row in collect_rows([(g, "probe") for g in upcoming], now):
        log(f"probe row: {row}")
    log(f"probe done for {len(upcoming)} game(s); nothing written")


def main() -> int:
    now = dt.datetime.now(dt.timezone.utc)
    today = dt.datetime.now(NEW_YORK).date()
    try:
        games = scheduled_games([today, today + dt.timedelta(days=1)])
    except RuntimeError as exc:
        log(f"schedule fetch failed: {exc}")
        return 1
    if "--probe" in sys.argv:
        probe(games, now)
        return 0
    snapshots, results = read_csv(SNAPSHOTS), read_csv(RESULTS)
    done = {(r["game_key"], r["stage"]) for r in snapshots}
    due = due_stages(games, done, now)
    new_snapshots = collect_rows(due, now) if due else []
    new_results = collect_results(snapshots, results, now)
    append_csv(SNAPSHOTS, SNAPSHOT_FIELDS, new_snapshots)
    append_csv(RESULTS, RESULT_FIELDS, new_results)
    log(f"{len(games)} upcoming games, {len(due)} due, {len(new_snapshots)} snapshots, {len(new_results)} results")
    if new_snapshots or new_results:
        commit_logs(len(new_snapshots), len(new_results))
    return 0


if __name__ == "__main__":
    sys.exit(main())
