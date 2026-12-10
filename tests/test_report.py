"""Unit tests for the dashboard data builder. Synthetic rows only; no files, no network."""
import math
import unittest

from tracker import report


def row(kalshi: float, books: float, y, tip: str = "2026-12-11T00:00:00+00:00", key: str = "k") -> dict:
    return {"key": key, "day": "2026-12-10", "away": "AAA", "home": "BBB", "tip": tip,
            "kalshi": kalshi, "books": books, "y": y}


def snap(key: str, stage: str = "pre", books: str = "0.6") -> dict:
    return {"game_key": key, "stage": stage, "b_fair_home": books, "k_mid": "0.55", "away": "AAA",
            "home": "BBB", "tip_utc": "2026-12-11T00:00:00+00:00"}


class Clean(unittest.TestCase):
    def test_nan_and_infinity_become_null_at_any_depth(self):
        cleaned = report.clean({"a": float("nan"), "b": [1.0, float("inf")], "c": {"d": -math.inf}})
        self.assertEqual(cleaned, {"a": None, "b": [1.0, None], "c": {"d": None}})

    def test_ordinary_values_pass_through(self):
        self.assertEqual(report.clean({"a": 0.5, "b": "x", "c": None}), {"a": 0.5, "b": "x", "c": None})


class ForwardRows(unittest.TestCase):
    def test_only_the_comparison_stage_is_used(self):
        rows = report.forward_rows([snap("g1", "early"), snap("g2", "pre")], [])
        self.assertEqual([r["key"] for r in rows], ["g2"])

    def test_result_is_joined_by_game_key(self):
        rows = report.forward_rows([snap("g1")], [{"game_key": "g1", "home_win": "1"}])
        self.assertEqual(rows[0]["y"], 1)

    def test_game_without_result_has_no_outcome_yet(self):
        self.assertIsNone(report.forward_rows([snap("g1")], [])[0]["y"])

    def test_snapshot_without_book_price_is_skipped(self):
        self.assertEqual(report.forward_rows([snap("g1", books="")], []), [])


class Comparison(unittest.TestCase):
    def test_no_finished_games_gives_only_the_status_fields(self):
        summary = report.comparison([row(0.6, 0.6, None)])
        self.assertEqual((summary["n"], summary["ready"]), (0, False))
        self.assertNotIn("kalshi_brier", summary)

    def test_below_the_minimum_the_comparison_is_not_ready(self):
        rows = [row(0.6, 0.55, 1) for _ in range(report.MIN_GAMES_FOR_COMPARISON - 1)]
        self.assertFalse(report.comparison(rows)["ready"])

    def test_at_the_minimum_the_comparison_is_ready(self):
        rows = [row(0.6, 0.55, 1) for _ in range(report.MIN_GAMES_FOR_COMPARISON)]
        self.assertTrue(report.comparison(rows)["ready"])

    def test_identical_prices_give_zero_difference(self):
        rows = [row(0.7, 0.7, i % 2) for i in range(10)]
        summary = report.comparison(rows)
        self.assertAlmostEqual(summary["paired_diff"], 0.0)
        self.assertAlmostEqual(summary["kalshi_brier"], summary["books_brier"])

    def test_positive_difference_means_books_were_closer(self):
        rows = [row(0.5, 0.9, 1), row(0.5, 0.8, 1), row(0.5, 0.95, 1)]
        self.assertGreater(report.comparison(rows)["paired_diff"], 0)

    def test_brier_is_mean_squared_gap_to_outcome(self):
        summary = report.comparison([row(0.8, 0.6, 1), row(0.8, 0.6, 0)])
        self.assertAlmostEqual(summary["kalshi_brier"], (0.04 + 0.64) / 2)
        self.assertAlmostEqual(summary["mean_abs_gap"], 0.2)


class RecentGames(unittest.TestCase):
    def test_newest_games_first_and_capped(self):
        # y doubles as a marker for which day each row came from, so order can be checked.
        rows = [row(0.5, 0.5, day, tip=f"2026-12-{day:02d}T00:00:00+00:00") for day in range(1, 29)]
        recent = report.recent_games(rows)
        self.assertEqual(len(recent), report.RECENT_GAMES)
        self.assertEqual([g["home_won"] for g in recent[:3]], [28, 27, 26])

    def test_gap_is_kalshi_minus_books(self):
        recent = report.recent_games([row(0.62, 0.60, None)])
        self.assertAlmostEqual(recent[0]["gap"], 0.02)
        self.assertIsNone(recent[0]["home_won"])


if __name__ == "__main__":
    unittest.main()
