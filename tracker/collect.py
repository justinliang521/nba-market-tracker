"""Step 1 collector: settled Kalshi NBA game markets + ESPN schedule -> data/games.csv.

Run: python3 -m tracker.collect

For every settled game it records the Kalshi home-team price (midpoint of the
yes bid and ask) from the last 1-minute candle ending at least 30 minutes
before tip-off, plus who actually won. Responses are cached under data/ so a
re-run only fetches what is missing. Read-only: no key, no orders.
"""
import csv
import datetime as dt
import json
import ssl
import time
import urllib.error
import urllib.request
from pathlib import Path

try:  # Homebrew Python ships without a CA bundle; certifi supplies one. Verification stays on.
    import certifi
    SSL_CONTEXT = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    SSL_CONTEXT = None

DATA = Path(__file__).resolve().parent.parent / "data"
KALSHI = "https://external-api.kalshi.com/trade-api/v2"
ESPN_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates={day}"
SERIES = "KXNBAGAME"
USER_AGENT = "nba-market-tracker/0.1 (personal research, read-only)"
SNAPSHOT_MIN_BEFORE_TIP = 30
WINDOW_MIN = 180
FIRST_DAY = dt.date(2025, 4, 1)  # Kalshi's NBA game-winner markets start in mid-April 2025
RECENT_DAYS_UNCACHED = 2  # scoreboards this recent may still be changing, so never cache them
HISTORICAL_MAX_AGE_S = 86400
PAUSE_SECONDS = 0.15
RETRIES = 3
ESPN_TO_KALSHI = {"SA": "SAS", "NY": "NYK", "GS": "GSW", "NO": "NOP", "UTAH": "UTA", "WSH": "WAS"}
FIELDS = ["event_ticker", "game_date", "season", "tip_utc", "season_type", "home", "away", "p_home_mid",
          "home_bid", "home_ask", "spread", "snapshot_ts", "minutes_before_tip",
          "home_win_kalshi", "home_win_espn"]


def get_json(url: str) -> dict:
    """GET with a few retries. Raises RuntimeError naming the failure kind."""
    kind = "error"
    for attempt in range(RETRIES):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=30, context=SSL_CONTEXT) as resp:
                return json.load(resp)
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            kind = type(exc).__name__
            if attempt < RETRIES - 1:
                time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"request failed after {RETRIES} tries ({kind}): {url.split('?')[0]}")


def cached_json(path: Path, url: str) -> dict:
    if path.exists():
        return json.loads(path.read_text())
    body = get_json(url)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(body))
    time.sleep(PAUSE_SECONDS)
    return body


def kalshi_code(espn_abbr: str) -> str:
    return ESPN_TO_KALSHI.get(espn_abbr, espn_abbr)


def season_label(day: dt.date) -> str:
    """NBA season a date belongs to; seasons run roughly August to the following July."""
    start = day.year if day.month >= 8 else day.year - 1
    return f"{start}-{str(start + 1)[2:]}"


def parse_espn_event(event: dict, day: dt.date) -> dict | None:
    comp = event["competitions"][0]
    if event["status"]["type"]["name"] != "STATUS_FINAL":
        return None
    sides = {c["homeAway"]: c for c in comp["competitors"]}
    if set(sides) != {"home", "away"}:
        return None
    codes = {side: sides[side].get("team", {}).get("abbreviation") for side in sides}
    if not all(codes.values()):  # All-Star and exhibition games have teams without an abbreviation
        return None
    return {
        "day": day,
        "tip": dt.datetime.fromisoformat(event["date"].replace("Z", "+00:00")),
        "season_type": event.get("season", {}).get("type"),
        "home": kalshi_code(codes["home"]),
        "away": kalshi_code(codes["away"]),
        "home_win": bool(sides["home"].get("winner")),
    }


def espn_day(day: dt.date, today: dt.date) -> dict:
    tag = day.strftime("%Y%m%d")
    url = ESPN_URL.format(day=tag)
    if day >= today - dt.timedelta(days=RECENT_DAYS_UNCACHED):
        return get_json(url)
    return cached_json(DATA / "espn" / f"{tag}.json", url)


def espn_games(last_day: dt.date) -> list[dict]:
    games = []
    day = FIRST_DAY
    while day <= last_day:
        body = espn_day(day, last_day)
        parsed = (parse_espn_event(e, day) for e in body.get("events", []))
        games.extend(g for g in parsed if g)
        day += dt.timedelta(days=1)
    return games


def parse_event_ticker(event_ticker: str) -> tuple[dt.date, str, str]:
    """KXNBAGAME-26DEC08BOSATL -> (2026-12-08, 'BOS', 'ATL')."""
    code = event_ticker.split("-", 1)[1]
    day = dt.datetime.strptime(code[:7], "%y%b%d").date()
    return day, code[7:10], code[10:13]


def to_float(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def snapshot_price(candles: list[dict], cutoff_ts: int) -> dict | None:
    """Last candle ending at or before the cutoff with a sane two-sided quote."""
    usable = [c for c in candles if c["end_period_ts"] <= cutoff_ts]
    for candle in reversed(usable):
        bid = to_float(_close(candle.get("yes_bid", {})))
        ask = to_float(_close(candle.get("yes_ask", {})))
        if bid is not None and ask is not None and 0 < bid <= ask < 1:
            return {"bid": bid, "ask": ask, "ts": candle["end_period_ts"]}
    return None


def _close(side: dict):
    """Live candles name the field close_dollars; the historical archive calls it close."""
    return side.get("close_dollars", side.get("close"))


def home_candles(event_ticker: str, game: dict, historical: bool, start: int, cutoff: int) -> list[dict]:
    """One-minute candles for the home team's market, from whichever endpoint holds the game."""
    home_ticker = f"{event_ticker}-{game['home']}"
    window = f"start_ts={start}&end_ts={cutoff}&period_interval=1"
    if historical:
        body = cached_json(DATA / "candles" / f"hist-{home_ticker}.json",
                           f"{KALSHI}/historical/markets/{home_ticker}/candlesticks?{window}")
        return body.get("candlesticks", [])
    body = cached_json(DATA / "candles" / f"{event_ticker}.json",
                       f"{KALSHI}/series/{SERIES}/events/{event_ticker}/candlesticks?{window}")
    tickers = body.get("market_tickers", [])
    return body["market_candlesticks"][tickers.index(home_ticker)] if home_ticker in tickers else []


def build_row(event_ticker: str, game: dict, home_won_kalshi: bool, historical: bool = False) -> dict | None:
    cutoff = int(game["tip"].timestamp()) - SNAPSHOT_MIN_BEFORE_TIP * 60
    start = cutoff - (WINDOW_MIN - SNAPSHOT_MIN_BEFORE_TIP) * 60
    snap = snapshot_price(home_candles(event_ticker, game, historical, start, cutoff), cutoff)
    if snap is None:
        return None
    return {
        "event_ticker": event_ticker,
        "game_date": game["day"].isoformat(),
        "season": season_label(game["day"]),
        "tip_utc": game["tip"].isoformat(),
        "season_type": game["season_type"],
        "home": game["home"],
        "away": game["away"],
        "p_home_mid": round((snap["bid"] + snap["ask"]) / 2, 4),
        "home_bid": snap["bid"],
        "home_ask": snap["ask"],
        "spread": round(snap["ask"] - snap["bid"], 4),
        "snapshot_ts": snap["ts"],
        "minutes_before_tip": round((game["tip"].timestamp() - snap["ts"]) / 60, 1),
        "home_win_kalshi": int(home_won_kalshi),
        "home_win_espn": int(game["home_win"]),
    }


def all_pages(url_base: str) -> list[dict]:
    """Follow Kalshi's cursor until the listing is exhausted."""
    markets, cursor = [], ""
    while True:
        body = get_json(url_base + (f"&cursor={cursor}" if cursor else ""))
        markets += body["markets"]
        cursor = body.get("cursor", "")
        if not cursor:
            return markets


def historical_markets() -> list[dict]:
    """Archived NBA game markets (settled before Kalshi's historical cutoff). Cached for a day."""
    path = DATA / "kalshi_historical_raw.json"
    if path.exists() and time.time() - path.stat().st_mtime < HISTORICAL_MAX_AGE_S:
        return json.loads(path.read_text())["markets"]
    markets = all_pages(f"{KALSHI}/historical/markets?series_ticker={SERIES}&limit=1000")
    path.write_text(json.dumps({"markets": markets}))
    return markets


def settled_events() -> dict[str, dict]:
    """event_ticker -> {'results': {team: 'yes'|'no'}, 'historical': bool} for every settled game.

    The live list is fetched fresh each run so newly finished games appear; if a game is in
    both the live list and the archive, the live copy wins.
    """
    live = all_pages(f"{KALSHI}/markets?series_ticker={SERIES}&status=settled&limit=1000")
    events: dict[str, dict] = {}
    for is_historical, markets in ((True, historical_markets()), (False, live)):
        for market in markets:
            team = market["ticker"].rsplit("-", 1)[1]
            entry = events.setdefault(market["event_ticker"], {"results": {}, "historical": is_historical})
            entry["results"][team] = market["result"]
            entry["historical"] = is_historical
    return events


def main() -> None:
    events = settled_events()
    games = espn_games(dt.date.today())
    by_key = {(g["day"], frozenset((g["home"], g["away"]))): g for g in games}
    rows, skipped = [], {"no_espn_match": [], "no_price": [], "no_result": []}
    for event_ticker, entry in sorted(events.items()):
        results = entry["results"]
        day, team_a, team_b = parse_event_ticker(event_ticker)
        game = by_key.get((day, frozenset((team_a, team_b))))
        if game is None:
            skipped["no_espn_match"].append(event_ticker)
        elif game["home"] not in results or results[game["home"]] not in ("yes", "no"):
            skipped["no_result"].append(event_ticker)
        else:
            row = build_row(event_ticker, game, results[game["home"]] == "yes", entry["historical"])
            if row is None:
                skipped["no_price"].append(event_ticker)
            else:
                rows.append(row)
    DATA.mkdir(exist_ok=True)
    with open(DATA / "games.csv", "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"games with a price: {len(rows)} of {len(events)} settled events")
    for reason, items in skipped.items():
        print(f"  skipped {reason}: {len(items)} {items[:5]}")
    mismatches = [r["event_ticker"] for r in rows if r["home_win_kalshi"] != r["home_win_espn"]]
    print(f"Kalshi vs ESPN winner disagreements: {len(mismatches)} {mismatches[:5]}")


if __name__ == "__main__":
    main()
