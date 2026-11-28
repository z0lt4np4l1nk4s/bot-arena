"""Tests for running the matches of a series in parallel."""

import time
import unittest

from applications import wait_for
from arena.bots.source import BotSource
from arena.rules import Rules
from arena.runtime.series import (
    SeriesMatchResult,
    SeriesRun,
    default_workers,
    series_jobs,
)

SHORT = Rules(duel_max_turns=20)
MEDIUM = BotSource.builtin("Medium")
EASY = BotSource.builtin("Easy")


class SeriesRunTest(unittest.TestCase):
    def start(self, run: SeriesRun) -> list[SeriesMatchResult]:
        """Start ``run``, stop it after the test, and collect its results."""
        self.addCleanup(self.finish, run)
        run.start()
        return []

    def finish(self, run: SeriesRun) -> None:
        run.stop()
        wait_for(lambda: not run.is_running, 30, run.poll)

    def test_series_runs_every_job(self) -> None:
        run = SeriesRun(series_jobs(MEDIUM, EASY, 4, 1, SHORT), workers=2)
        results = self.start(run)
        self.assertTrue(
            wait_for(
                lambda: not run.is_running,
                60,
                lambda: results.extend(run.poll()),
            )
        )
        results.extend(run.poll())
        self.assertEqual(len(results), 4)
        self.assertEqual((run.total, run.finished), (4, 4))
        self.assertEqual(run.failures, [])

    def test_results_arrive_while_it_runs(self) -> None:
        run = SeriesRun(series_jobs(MEDIUM, EASY, 6, 1, SHORT), workers=1)
        results = self.start(run)
        counts: list[int] = []

        def collect() -> None:
            new = run.poll()
            if new:
                results.extend(new)
                counts.append(len(results))

        wait_for(lambda: not run.is_running, 60, collect)
        collect()
        self.assertEqual(len(results), 6)
        self.assertGreater(len(counts), 1)

    def test_stop_cancels_waiting_jobs_and_ends(self) -> None:
        jobs = series_jobs(MEDIUM, EASY, 8, 1, SHORT)
        run = SeriesRun(jobs, workers=1)
        results = self.start(run)
        wait_for(lambda: bool(results), 60, lambda: results.extend(run.poll()))
        started = time.monotonic()
        run.stop()
        self.assertLess(time.monotonic() - started, 0.5)
        self.assertTrue(
            wait_for(
                lambda: not run.is_running,
                20,
                lambda: results.extend(run.poll()),
            )
        )
        self.assertLess(len(results), 8)

    def test_failing_job_is_reported(self) -> None:
        nobody = BotSource.builtin("Nobody")
        run = SeriesRun(series_jobs(nobody, EASY, 2, 1, SHORT), workers=1)
        results = self.start(run)
        wait_for(
            lambda: not run.is_running, 60, lambda: results.extend(run.poll())
        )
        results.extend(run.poll())
        self.assertEqual(results, [])
        self.assertEqual(run.finished, 2)
        self.assertEqual(len(run.failures), 2)
        self.assertIn("Nobody", run.failures[0])

    def test_default_workers_is_between_one_and_eight(self) -> None:
        self.assertTrue(1 <= default_workers() <= 8)


if __name__ == "__main__":
    unittest.main()
