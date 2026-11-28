"""Tests for series: jobs, one match per job and the statistics."""

import concurrent.futures
import multiprocessing
import unittest
from datetime import datetime
from pathlib import Path

from arena.api import distances_from
from arena.bots.source import BotSource
from arena.model.side import Side
from arena.rules import Rules
from arena.runtime.series import (
    BotTally,
    SeriesJob,
    SeriesMatchResult,
    play_series_match,
    series_jobs,
    summarize,
)

BOT_FILES = Path(__file__).parent / "bot_files"
RULES = Rules(
    duel_max_turns=30, turn_time_limit_ms=200, bot_kill_timeout_ms=600
)
MEDIUM = BotSource.builtin("Medium")
EASY = BotSource.builtin("Easy")
NOON = datetime(2026, 11, 28, 12, 0)


def tally(delivered: int = 0, errors: int = 0) -> BotTally:
    """A tally with 10 answered turns of 2 ms each."""
    return BotTally(delivered, 20.0, 10, errors, 0)


def result(
    first_is_blue: bool, winner: Side | None, blue: int, red: int
) -> SeriesMatchResult:
    """A finished series match with the given delivered crystals."""
    return SeriesMatchResult(
        seed=1,
        first_is_blue=first_is_blue,
        winner=winner,
        tallies={Side.BLUE: tally(blue), Side.RED: tally(red)},
        turns=30,
    )


class SeriesJobsTest(unittest.TestCase):
    def test_jobs_swap_sides_per_seed(self) -> None:
        jobs = series_jobs(MEDIUM, EASY, 4, 10, RULES)
        self.assertEqual(
            [(job.seed, job.blue, job.red, job.first_is_blue) for job in jobs],
            [
                (10, MEDIUM, EASY, True),
                (10, EASY, MEDIUM, False),
                (11, MEDIUM, EASY, True),
                (11, EASY, MEDIUM, False),
            ],
        )

    def test_odd_or_too_small_count_is_rejected(self) -> None:
        for matches in (0, 1, 3, -2):
            with self.subTest(matches=matches), self.assertRaises(ValueError):
                series_jobs(MEDIUM, EASY, matches, 0, RULES)


class PlaySeriesMatchTest(unittest.TestCase):
    def test_play_series_match_reports_winner_and_tallies(self) -> None:
        # Long enough for Medium to bring its first crystals home.
        longer = Rules(duel_max_turns=80)
        played = play_series_match(SeriesJob(3, MEDIUM, EASY, True, longer))
        self.assertEqual((played.seed, played.first_is_blue), (3, True))
        self.assertEqual(played.turns, 80)
        blue = played.tallies[Side.BLUE]
        self.assertEqual(blue.answers, 80)
        self.assertGreater(blue.delivered, 0)
        self.assertEqual((blue.errors, blue.timeouts), (0, 0))

    def test_path_cache_is_cleared_after_a_match(self) -> None:
        play_series_match(SeriesJob(3, MEDIUM, EASY, True, RULES))
        self.assertEqual(distances_from.cache_size(), 0)

    def test_user_bot_errors_are_counted(self) -> None:
        crashing = BotSource.from_file(BOT_FILES / "crashing.py")
        played = play_series_match(SeriesJob(3, crashing, EASY, True, RULES))
        self.assertEqual(played.tallies[Side.BLUE].errors, 30)

    def test_hanging_user_bot_times_out_in_a_worker(self) -> None:
        hanging = BotSource.from_file(BOT_FILES / "hanging.py")
        short = Rules(
            duel_max_turns=6, turn_time_limit_ms=200, bot_kill_timeout_ms=600
        )
        context = multiprocessing.get_context("spawn")
        with concurrent.futures.ProcessPoolExecutor(
            1, mp_context=context
        ) as pool:
            played = pool.submit(
                play_series_match, SeriesJob(1, EASY, hanging, True, short)
            ).result(timeout=60)
        self.assertEqual(played.turns, 6)
        self.assertGreater(played.tallies[Side.RED].timeouts, 0)


class SummarizeTest(unittest.TestCase):
    def test_summary_counts_add_up(self) -> None:
        results = [
            result(True, Side.BLUE, 8, 3),
            result(False, Side.BLUE, 6, 8),
            result(True, None, 5, 5),
            result(False, Side.RED, 2, 8),
        ]
        summary = summarize(results, "Hard", "Medium", 5, NOON, stopped=False)
        first, second = summary.first, summary.second
        self.assertEqual(summary.matches, 4)
        for bot in (first, second):
            self.assertEqual(bot.wins + bot.losses + bot.draws, 4)
        self.assertEqual(first.wins, second.losses)
        self.assertEqual(first.losses, second.wins)

    def test_summary_per_bot_not_per_side(self) -> None:
        # First is Blue in the first match and Red in the second.
        results = [
            result(True, Side.BLUE, 8, 2),
            result(False, Side.RED, 4, 6),
        ]
        summary = summarize(results, "Hard", "Medium", 5, NOON, stopped=False)
        self.assertEqual((summary.first.wins, summary.second.wins), (2, 0))
        self.assertEqual(summary.first.average_delivered, 7.0)
        self.assertEqual(summary.second.average_delivered, 3.0)
        self.assertEqual(summary.first.average_thinking_ms, 2.0)

    def test_win_percent(self) -> None:
        results = [result(True, Side.BLUE, 8, 2)] * 3 + [
            result(True, Side.RED, 2, 8)
        ]
        summary = summarize(results, "Hard", "Medium", 5, NOON, stopped=True)
        self.assertEqual(summary.first.win_percent, 75.0)
        self.assertTrue(summary.stopped)


if __name__ == "__main__":
    unittest.main()
