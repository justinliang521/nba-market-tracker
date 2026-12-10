"""Unit tests for the history collector and the stage/season breakdowns. Synthetic data only."""
import datetime as dt
import unittest

from tracker import analyze, collect


def candle(end_ts: int, bid, ask, historical: bool = False) -> dict:
    key = "close" if historical else "close_dollars"
    return {"end_period_ts": end_ts, "yes_bid": {key: bid}, "yes_ask": {key: ask}}


def espn_event(status="STATUS_FINAL", home="BOS", away="NYK", season_type=2) -> dict:
    team = lambda code, side, win: {"homeAway": side, "winner": win, "team": ({"abbreviation": code} if code else {})}
    return {"date": "2026-12-11T00:30Z", "status": {"type": {"name": status}}, "season": {"type": season_type},
            "competitions": [{"competitors": [team(home, "home", True), team(away, "away", False)]}]}


def game(p: float, y: int, season_type="2", season="2025-26", minutes=30.0, spread=0.02) -> dict:
    return {"p": p, "y": y, "season_type": season_type, "season": season, "minutes": minutes, "spread": spread}


class SeasonLabel(unittest.TestCase):
    def test_spring_date_belongs_to_the_season_that_started_the_previous_year(self):
        self.assertEqual(collect.season_label(dt.date(2025, 4, 20)), "2024-25")

    def test_october_date_starts_a_new_season(self):
        self.assertEqual(collect.season_label(dt.date(2025, 10, 22)), "2025-26")

    def test_season_rolls_over_in_august(self):
        self.assertEqual(collect.season_label(dt.date(2026, 7, 31)), "2025-26")
        self.assertEqual(collect.season_label(dt.date(2026, 8, 1)), "2026-27")


class Codes(unittest.TestCase):
    def test_espn_abbreviations_map_to_kalshi_codes(self):
        self.assertEqual([collect.kalshi_code(c) for c in ("SA", "NY", "GS", "NO", "UTAH", "WSH", "BOS")],
                         ["SAS", "NYK", "GSW", "NOP", "UTA", "WAS", "BOS"])

    def test_event_ticker_is_parsed_into_date_and_teams(self):
        self.assertEqual(collect.parse_event_ticker("KXNBAGAME-26DEC08BOSATL"), (dt.date(2026, 12, 8), "BOS", "ATL"))


class SnapshotPrice(unittest.TestCase):
    def test_live_candle_shape_is_read(self):
        snap = collect.snapshot_price([candle(100, "0.60", "0.62")], 200)
        self.assertEqual((snap["bid"], snap["ask"], snap["ts"]), (0.60, 0.62, 100))

    def test_historical_candle_shape_is_read(self):
        snap = collect.snapshot_price([candle(100, "0.60", "0.62", historical=True)], 200)
        self.assertEqual((snap["bid"], snap["ask"]), (0.60, 0.62))

    def test_candles_after_the_cutoff_are_ignored(self):
        snap = collect.snapshot_price([candle(100, "0.60", "0.62"), candle(300, "0.90", "0.92")], 200)
        self.assertEqual(snap["ts"], 100)

    def test_one_sided_quote_falls_back_to_the_previous_candle(self):
        snap = collect.snapshot_price([candle(100, "0.60", "0.62"), candle(150, "0.00", "0.62")], 200)
        self.assertEqual(snap["ts"], 100)

    def test_no_usable_candle_gives_none(self):
        self.assertIsNone(collect.snapshot_price([candle(100, None, None)], 200))


class EspnEvents(unittest.TestCase):
    DAY = dt.date(2026, 12, 10)

    def test_final_game_is_parsed(self):
        parsed = collect.parse_espn_event(espn_event(), self.DAY)
        self.assertEqual((parsed["home"], parsed["away"], parsed["home_win"], parsed["season_type"]), ("BOS", "NYK", True, 2))

    def test_unfinished_game_is_skipped(self):
        self.assertIsNone(collect.parse_espn_event(espn_event(status="STATUS_SCHEDULED"), self.DAY))

    def test_team_without_abbreviation_is_skipped_instead_of_crashing(self):
        self.assertIsNone(collect.parse_espn_event(espn_event(away=None), self.DAY))


class Breakdowns(unittest.TestCase):
    def test_preseason_games_are_excluded_but_playoffs_and_play_in_are_kept(self):
        games = [game(0.6, 1, "1"), game(0.6, 1, "2"), game(0.6, 1, "3"), game(0.6, 1, "5")]
        kept, counts = analyze.select(games)
        self.assertEqual((len(kept), counts["competitive"]), (3, 3))

    def test_stale_or_wide_spread_snapshots_are_dropped(self):
        kept, counts = analyze.select([game(0.6, 1, minutes=120), game(0.6, 1, spread=0.5), game(0.6, 1)])
        self.assertEqual((len(kept), counts["dropped_stale"], counts["dropped_wide_spread"]), (1, 1, 1))

    def test_stage_table_uses_readable_labels_in_order(self):
        games = [game(0.6, 1, "3"), game(0.7, 0, "3"), game(0.6, 1, "2"), game(0.7, 1, "2")]
        self.assertEqual([r["label"] for r in analyze.by_stage(games)], ["Regular season", "Playoffs"])

    def test_groups_with_fewer_than_two_games_are_skipped(self):
        games = [game(0.6, 1, "2"), game(0.7, 0, "2"), game(0.6, 1, "5")]
        self.assertEqual([r["label"] for r in analyze.by_stage(games)], ["Regular season"])

    def test_season_table_is_sorted_and_counts_games(self):
        games = [game(0.6, 1, season="2025-26"), game(0.7, 0, season="2025-26"),
                 game(0.6, 1, season="2024-25"), game(0.6, 0, season="2024-25")]
        rows = analyze.by_season(games)
        self.assertEqual([(r["label"], r["n"]) for r in rows], [("2024-25", 2), ("2025-26", 2)])


if __name__ == "__main__":
    unittest.main()
