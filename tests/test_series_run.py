"""Tests for running the matches of a series in parallel."""

import time
import unittest
from collections.abc import Callable
from concurrent.futures import Executor, Future
from pathlib import Path
from unittest import mock

from applications import wait_for
from arena.bots.source import BotSource
from arena.model.side import Side
from arena.rules import Rules
from arena.runtime.series import (
    BotTally,
    SeriesMatchResult,
    SeriesRun,
    default_workers,
    series_jobs,
    start_worker,
)
from arena.utilities.logger import LogSettings

SHORT = Rules(duel_max_turns=20)
BOT_FILES = Path(__file__).parent / "bot_files"


class LateCallbackFuture(Future[SeriesMatchResult]):
    """A future whose done-callbacks run only when the test says so.

    A real future also marks itself done a moment before it calls its
    callbacks; this widens that moment.
    """

    def __init__(self) -> None:
        super().__init__()
        self.waiting: list[Callable[[Future[SeriesMatchResult]], object]] = []

    def add_done_callback(
        self, fn: Callable[[Future[SeriesMatchResult]], object]
    ) -> None:
        self.waiting.append(fn)

    def run_callbacks(self) -> None:
        for callback in self.waiting:
            callback(self)


class LateCallbackExecutor(Executor):
    """Hands out futures that the test finishes by hand."""

    def __init__(self) -> None:
        self.futures: list[LateCallbackFuture] = []

    def submit(  # type: ignore[override]
        self,
        fn: Callable[..., object],
        /,
        *args: object,
        **kwargs: object,
    ) -> LateCallbackFuture:
        # The signature of Executor.submit is generic; this fake only needs
        # to remember the future.
        future = LateCallbackFuture()
        self.futures.append(future)
        return future

    def shutdown(
        self, wait: bool = True, *, cancel_futures: bool = False
    ) -> None:
        """Nothing to release."""


def finished_result(seed: int) -> SeriesMatchResult:
    """A draw with empty tallies."""
    empty = BotTally(0, 0.0, 0, 0, 0)
    return SeriesMatchResult(
        seed, True, None, {Side.BLUE: empty, Side.RED: empty}, 20
    )


MEDIUM = BotSource.builtin("Medium")
EASY = BotSource.builtin("Easy")


class WorkerStartTest(unittest.TestCase):
    def test_worker_sets_up_logging_like_the_app(self) -> None:
        # A fresh (spawned) worker has no logging until it is set up, so
        # errors in it would vanish.
        settings = LogSettings()
        target = "arena.runtime.series.configure_logging"
        with mock.patch(target) as configure:
            start_worker(mock.Mock(), settings)
        configure.assert_called_once_with(settings)

    def test_worker_without_settings_leaves_logging_alone(self) -> None:
        with mock.patch("arena.runtime.series.configure_logging") as configure:
            start_worker(mock.Mock(), None)
        configure.assert_not_called()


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

    def test_no_result_is_lost_while_callbacks_are_late(self) -> None:
        executor = LateCallbackExecutor()
        run = SeriesRun(
            series_jobs(MEDIUM, EASY, 2, 1, SHORT),
            workers=1,
            executor_factory=lambda _workers: executor,
        )
        run.start()
        for index, future in enumerate(executor.futures):
            future.set_result(finished_result(index))
        # Both futures are done, but their results are not handed over yet.
        self.assertEqual(run.poll(), [])
        self.assertTrue(run.is_running)
        for future in executor.futures:
            future.run_callbacks()
        self.assertEqual(len(run.poll()), 2)
        self.assertFalse(run.is_running)

    def test_stop_ends_running_matches_of_a_hanging_bot(self) -> None:
        hanging = BotSource.from_file(BOT_FILES / "always_hanging.py")
        rules = Rules(turn_time_limit_ms=200, bot_kill_timeout_ms=600)
        run = SeriesRun(series_jobs(EASY, hanging, 2, 1, rules), workers=1)
        results = self.start(run)
        # Let the worker start and get stuck in the first match.
        wait_for(lambda: False, 4, lambda: results.extend(run.poll()))
        run.stop()
        self.assertTrue(
            wait_for(
                lambda: not run.is_running,
                15,
                lambda: results.extend(run.poll()),
            )
        )

    def test_default_workers_is_between_one_and_eight(self) -> None:
        self.assertTrue(1 <= default_workers() <= 8)


if __name__ == "__main__":
    unittest.main()
