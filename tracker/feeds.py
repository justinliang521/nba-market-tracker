"""Live feeds for the forward logger: ESPN schedule/results, Kalshi open markets, sportsbook moneylines.

Everything here is read-only. The SportsGameOdds key is read from an env file and is
never printed or put in an error message (get_json strips the query string).
"""
import datetime as dt
import os
from pathlib import Path
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from tracker.collect import (ESPN_URL, KALSHI, SERIES, get_json, kalshi_code,
                             parse_espn_event, parse_event_ticker, to_float)

SGO_URL = "https://api.sportsgameodds.com/v2/events"
ENV_FILE = Path(os.environ.get("NBA_TRACKER_ENV", Path.home() / "prop-picker" / ".env"))
NEW_YORK = ZoneInfo("America/New_York")
HOME_ODD = "points-home-game-ml-home"
AWAY_ODD = "points-away-game-ml-away"
TIP_WINDOW = dt.timedelta(minutes=1)
SGO_TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"


class FeedError(Exception):
    """A feed was reachable but did not give usable data for this game."""


def game_key(day: dt.date, away: str, home: str) -> str:
    return f"{day.isoformat()}:{away}@{home}"


def load_sgo_key() -> str | None:
    if not ENV_FILE.exists():
        return None
    for line in ENV_FILE.read_text().splitlines():
        name, _, value = line.partition("=")
        if name.strip() == "SGO_API_KEY":
            return value.strip().strip('"').strip("'") or None
    return None


def scoreboard(day: dt.date) -> list[dict]:
    return get_json(ESPN_URL.format(day=day.strftime("%Y%m%d"))).get("events", [])


def scheduled_games(days: list[dt.date]) -> list[dict]:
    """Games ESPN lists as not yet started, for the given US-Eastern dates."""
    games = []
    for day in days:
        for event in scoreboard(day):
            if event["status"]["type"]["name"] != "STATUS_SCHEDULED":
                continue
            sides = {c["homeAway"]: c.get("team", {}).get("abbreviation")
                     for c in event["competitions"][0]["competitors"]}
            if not sides.get("home") or not sides.get("away"):  # All-Star / exhibition: no real team codes
                continue
            home, away = kalshi_code(sides["home"]), kalshi_code(sides["away"])
            games.append({"day": day, "home": home, "away": away, "key": game_key(day, away, home),
                          "tip": dt.datetime.fromisoformat(event["date"].replace("Z", "+00:00"))})
    return games


def final_games(day: dt.date) -> list[dict]:
    parsed = (parse_espn_event(event, day) for event in scoreboard(day))
    return [g for g in parsed if g]


def open_kalshi_markets() -> list[dict]:
    body = get_json(f"{KALSHI}/markets?series_ticker={SERIES}&status=open&limit=1000")
    return body.get("markets", [])


def kalshi_home_quote(markets: list[dict], game: dict) -> dict:
    """Bid/ask for 'home team wins' on this game, from an already-fetched market list."""
    for market in markets:
        day, team_a, team_b = parse_event_ticker(market["event_ticker"])
        if day != game["day"] or {team_a, team_b} != {game["home"], game["away"]}:
            continue
        if not market["ticker"].endswith(f"-{game['home']}"):
            continue
        bid, ask = to_float(market.get("yes_bid_dollars")), to_float(market.get("yes_ask_dollars"))
        if bid is None or ask is None or not 0 < bid <= ask < 1:
            raise FeedError("Kalshi quote missing or one-sided")
        return {"event_ticker": market["event_ticker"], "bid": bid, "ask": ask,
                "volume": to_float(market.get("volume_fp"))}
    raise FeedError("no open Kalshi market for this game")


def american_to_prob(odds) -> float:
    value = float(str(odds).replace("+", ""))
    return -value / (-value + 100) if value < 0 else 100 / (value + 100)


def devigged_home(home_odds, away_odds) -> float:
    home, away = american_to_prob(home_odds), american_to_prob(away_odds)
    return home / (home + away)


def sportsbook_views(api_key: str, tip: dt.datetime) -> dict[tuple[str, str], dict]:
    """One request per tip-off slot: {(away, home): view} for every game starting then.

    A view holds the vig-removed consensus home-win probability, its opening value and
    book freshness. Games whose odds are incomplete are left out of the result.
    """
    params = {"apiKey": api_key, "leagueID": "NBA", "finalized": "false",
              "startsAfter": (tip - TIP_WINDOW).strftime(SGO_TIME_FORMAT),
              "startsBefore": (tip + TIP_WINDOW).strftime(SGO_TIME_FORMAT),
              "oddIDs": f"{HOME_ODD},{AWAY_ODD}"}
    body = get_json(f"{SGO_URL}?{urlencode(params)}")
    if body.get("success") is False:
        raise FeedError("SportsGameOdds reported an error")
    views = {}
    for event in body.get("data", []):
        names = {s: kalshi_code(event["teams"][s]["names"]["short"]) for s in ("home", "away")}
        try:
            views[(names["away"], names["home"])] = _view_from_event(event)
        except FeedError:
            continue
    return views


def _view_from_event(event: dict) -> dict:
    home, away = event["odds"].get(HOME_ODD), event["odds"].get(AWAY_ODD)
    if not home or not away or not home.get("fairOdds") or not away.get("fairOdds"):
        raise FeedError("moneyline or fair odds missing")
    live = {name: b for name, b in (home.get("byBookmaker") or {}).items() if b.get("available")}
    updates = [b["lastUpdatedAt"] for b in live.values() if b.get("lastUpdatedAt")]
    open_fair = None
    if home.get("openFairOdds") and away.get("openFairOdds"):
        open_fair = devigged_home(home["openFairOdds"], away["openFairOdds"])
    return {"fair_home": devigged_home(home["fairOdds"], away["fairOdds"]),
            "book_home_odds": home.get("bookOdds"), "open_fair_home": open_fair,
            "n_books": len(live), "freshest": max(updates) if updates else None}
