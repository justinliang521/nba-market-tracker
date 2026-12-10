"""Unit tests for the forward logger's pure logic. No network, no real data."""
import csv
import datetime as dt
import tempfile
import unittest
from pathlib import Path

from tracker import feeds, snapshot

NOW = dt.datetime(2026, 12, 10, 23, 0, tzinfo=dt.timezone.utc)


def game(minutes_ahead: float, key: str = "2026-12-10:AAA@BBB") -> dict:
    return {"key": key, "tip": NOW + dt.timedelta(minutes=minutes_ahead), "home": "BBB", "away": "AAA",
            "day": dt.date(2026, 12, 10)}


def fake_event(home_fair="-200", away_fair="+180", fresh="2026-12-10T22:59:00.000Z") -> dict:
    book = {"available": True, "lastUpdatedAt": fresh}
    odd = {"bookOdds": "-210", "openFairOdds": "-150", "byBookmaker": {"a": book, "b": {**book, "available": False}}}
    return {"odds": {feeds.HOME_ODD: {**odd, "fairOdds": home_fair},
                     feeds.AWAY_ODD: {**odd, "fairOdds": away_fair, "openFairOdds": "+130"}}}


class OddsMath(unittest.TestCase):
    def test_negative_american_odds_convert_to_probability(self):
        self.assertAlmostEqual(feeds.american_to_prob(-350), 350 / 450)

    def test_positive_american_odds_with_plus_sign_convert(self):
        self.assertAlmostEqual(feeds.american_to_prob("+100"), 0.5)

    def test_even_two_sided_market_devigs_to_half(self):
        self.assertAlmostEqual(feeds.devigged_home(-110, -110), 0.5)

    def test_devigged_probabilities_of_both_sides_sum_to_one(self):
        home, away = feeds.devigged_home(-200, 180), feeds.devigged_home(180, -200)
        self.assertAlmostEqual(home + away, 1.0)


class SportsbookView(unittest.TestCase):
    def test_view_counts_only_available_books_and_reports_freshest(self):
        view = feeds._view_from_event(fake_event())
        self.assertEqual(view["n_books"], 1)
        self.assertEqual(view["freshest"], "2026-12-10T22:59:00.000Z")
        self.assertGreater(view["fair_home"], 0.5)

    def test_missing_fair_odds_raises_feed_error(self):
        with self.assertRaises(feeds.FeedError):
            feeds._view_from_event(fake_event(home_fair=None))


class KalshiQuote(unittest.TestCase):
    MARKET = {"event_ticker": "KXNBAGAME-26DEC10AAABBB", "ticker": "KXNBAGAME-26DEC10AAABBB-BBB",
              "yes_bid_dollars": "0.60", "yes_ask_dollars": "0.62", "volume_fp": "100.00"}

    def test_returns_home_market_quote(self):
        quote = feeds.kalshi_home_quote([self.MARKET], game(30))
        self.assertEqual((quote["bid"], quote["ask"]), (0.6, 0.62))

    def test_other_teams_market_is_ignored(self):
        away_market = {**self.MARKET, "ticker": "KXNBAGAME-26DEC10AAABBB-AAA"}
        with self.assertRaises(feeds.FeedError):
            feeds.kalshi_home_quote([away_market], game(30))

    def test_one_sided_book_is_rejected(self):
        empty = {**self.MARKET, "yes_bid_dollars": "0.00"}
        with self.assertRaises(feeds.FeedError):
            feeds.kalshi_home_quote([empty], game(30))


class StageWindows(unittest.TestCase):
    def stages(self, minutes_ahead: float, done=frozenset()) -> list[str]:
        return [stage for _, stage in snapshot.due_stages([game(minutes_ahead)], set(done), NOW)]

    def test_pre_stage_due_thirty_minutes_before_tip(self):
        self.assertEqual(self.stages(30), ["pre"])

    def test_early_stage_due_about_three_hours_before_tip(self):
        self.assertEqual(self.stages(165), ["early"])

    def test_nothing_due_between_the_windows(self):
        self.assertEqual(self.stages(90), [])

    def test_nothing_due_once_game_is_too_close_to_tip(self):
        self.assertEqual(self.stages(10), [])

    def test_stage_already_logged_is_not_due_again(self):
        self.assertEqual(self.stages(30, done={("2026-12-10:AAA@BBB", "pre")}), [])


class Freshness(unittest.TestCase):
    def test_missing_timestamp_counts_as_infinitely_old(self):
        self.assertEqual(snapshot.book_age_minutes(None, NOW), float("inf"))

    def test_age_is_measured_in_minutes(self):
        self.assertAlmostEqual(snapshot.book_age_minutes("2026-12-10T22:55:00.000Z", NOW), 5.0)


class PendingResults(unittest.TestCase):
    def row(self, hours_ago: float, key="2026-12-10:AAA@BBB") -> dict:
        return {"game_key": key, "tip_utc": (NOW - dt.timedelta(hours=hours_ago)).isoformat()}

    def test_game_finished_long_ago_is_pending(self):
        pending = snapshot.pending_result_games([self.row(4)], [], NOW)
        self.assertEqual(pending, {dt.date(2026, 12, 10): {"2026-12-10:AAA@BBB"}})

    def test_game_still_in_progress_is_not_pending(self):
        self.assertEqual(snapshot.pending_result_games([self.row(1)], [], NOW), {})

    def test_game_with_recorded_result_is_not_pending(self):
        results = [{"game_key": "2026-12-10:AAA@BBB"}]
        self.assertEqual(snapshot.pending_result_games([self.row(4)], results, NOW), {})


class CsvAppend(unittest.TestCase):
    def test_header_written_once_across_appends(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "log.csv"
            snapshot.append_csv(path, ["a", "b"], [{"a": 1, "b": 2}])
            snapshot.append_csv(path, ["a", "b"], [{"a": 3, "b": 4}])
            with open(path, newline="") as handle:
                rows = list(csv.reader(handle))
        self.assertEqual(rows, [["a", "b"], ["1", "2"], ["3", "4"]])

    def test_empty_append_creates_no_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "log.csv"
            snapshot.append_csv(path, ["a"], [])
            self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
