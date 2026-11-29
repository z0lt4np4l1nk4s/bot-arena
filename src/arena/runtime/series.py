"""Series: the same two bots play many duels, and the results add up.

Every seed is played twice with the sides swapped, so neither bot gets a
better start. One job is one match; jobs run in parallel worker processes
(see :class:`SeriesRun`). Inside a worker, built-in bots are called
directly, which is fast, and user bots run in their own process with the
usual time limits, so a bot that hangs cannot block the worker.
"""

import multiprocessing
import os
import queue
import threading
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import Executor, Future, ProcessPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from typing import Final

from arena.api import distances_from
from arena.bots.source import BotSource
from arena.engine.modes import Duel
from arena.model.side import Side
from arena.rules import Rules
from arena.runtime.bot_process import BotProcess
from arena.runtime.clients import BotClient, InProcessBotClient
from arena.runtime.match_runner import MatchRunner, StopSignal
from arena.storage.records import BotSummary, RecordedMatch, SeriesSummary
from arena.utilities.decorators import log_exceptions
from arena.utilities.logger import (
    LogSettings,
    configure_logging,
    get_logger,
)

MOST_WORKERS: Final = 8

logger: Final = get_logger("runtime")

# The stop signal of the series this worker process plays for, set by the
# pool's initializer. A worker plays one match at a time, so one signal per
# process is enough; in the window's own process the list stays empty.
_worker_stop_signal: list[StopSignal] = []


@dataclass(frozen=True)
class SeriesJob:
    """One match of a series; ``first_is_blue`` says who plays Blue."""

    seed: int
    blue: BotSource
    red: BotSource
    first_is_blue: bool
    rules: Rules


@dataclass(frozen=True)
class BotTally:
    """What one bot did in one match."""

    delivered: int
    thinking_ms: float
    answers: int
    errors: int
    timeouts: int


@dataclass(frozen=True)
class SeriesMatchResult:
    """The outcome of one series match (small, sent between processes)."""

    seed: int
    first_is_blue: bool
    winner: Side | None
    tallies: Mapping[Side, BotTally]
    turns: int


def series_jobs(
    first: BotSource,
    second: BotSource,
    matches: int,
    start_seed: int,
    rules: Rules,
) -> list[SeriesJob]:
    """The jobs of a series: every seed twice, with the sides swapped.

    Args:
        first: The first bot.
        second: The second bot.
        matches: How many matches; an even number of at least 2.
        start_seed: The first seed; the others follow one by one.
        rules: The rules of every match.

    Returns:
        The jobs, seed by seed, the first bot playing Blue first.

    Raises:
        ValueError: If ``matches`` is not an even number of at least 2.
    """
    if matches < 2 or matches % 2:
        message = "a series needs an even number of at least 2 matches"
        raise ValueError(message)
    jobs: list[SeriesJob] = []
    for seed in range(start_seed, start_seed + matches // 2):
        jobs.append(SeriesJob(seed, first, second, True, rules))
        jobs.append(SeriesJob(seed, second, first, False, rules))
    return jobs


@log_exceptions("runtime")
def play_series_match(job: SeriesJob) -> SeriesMatchResult:
    """Play one match of a series (runs in a worker process).

    Args:
        job: Which bots, seed and rules.

    Returns:
        The winner and each side's tally.
    """
    duel = Duel(job.rules)
    clients = {
        Side.BLUE: _client(job.blue, job.rules),
        Side.RED: _client(job.red, job.rules),
    }
    stop = _worker_stop_signal[0] if _worker_stop_signal else None
    try:
        match = MatchRunner(duel, clients).run(job.seed, stop)
    finally:
        # A worker plays many maps; their cached paths are not needed again.
        distances_from.cache_clear()
    final = match.turns[-1].state if match.turns else match.initial_state
    return SeriesMatchResult(
        seed=job.seed,
        first_is_blue=job.first_is_blue,
        winner=duel.winner(final),
        tallies={side: _tally(match, side) for side in clients},
        turns=final.turn,
    )


def summarize(  # noqa: PLR0913 - every value is part of the summary
    results: Sequence[SeriesMatchResult],
    first_name: str,
    second_name: str,
    start_seed: int,
    played_at: datetime,
    *,
    stopped: bool,
) -> SeriesSummary:
    """Add the results up per bot (not per side).

    >>> empty = summarize(
    ...     [], "Hard", "Easy", 1, datetime(2026, 1, 1), stopped=True
    ... )
    >>> empty.matches, empty.first.wins, empty.first.win_percent
    (0, 0, 0.0)
    """
    return SeriesSummary(
        series_id=None,
        played_at=played_at,
        matches=len(results),
        start_seed=start_seed,
        first=_bot_summary(results, first_name, first=True),
        second=_bot_summary(results, second_name, first=False),
        stopped=stopped,
    )


def _client(source: BotSource, rules: Rules) -> BotClient:
    """A built-in bot in this process, a user bot in its own process."""
    if source.is_builtin:
        return InProcessBotClient(source.create())
    return BotProcess(source, rules)


def _tally(match: RecordedMatch, side: Side) -> BotTally:
    """Count one side's answers, thinking time, errors and timeouts."""
    replies = [record.replies[side] for record in match.turns]
    answered = [reply for reply in replies if not reply.timed_out]
    final = match.turns[-1].state if match.turns else match.initial_state
    return BotTally(
        delivered=final.player(side).delivered,
        thinking_ms=sum(reply.elapsed_ms for reply in answered),
        answers=len(answered),
        errors=sum(reply.error is not None for reply in replies),
        timeouts=sum(reply.timed_out for reply in replies),
    )


def _bot_summary(
    results: Sequence[SeriesMatchResult], name: str, *, first: bool
) -> BotSummary:
    """The statistics of the first or the second bot."""
    wins = losses = draws = 0
    tallies: list[BotTally] = []
    for match in results:
        side = Side.BLUE if match.first_is_blue == first else Side.RED
        tallies.append(match.tallies[side])
        if match.winner is None:
            draws += 1
        elif match.winner is side:
            wins += 1
        else:
            losses += 1
    answers = sum(tally.answers for tally in tallies)
    return BotSummary(
        name=name,
        wins=wins,
        losses=losses,
        draws=draws,
        average_delivered=(
            sum(tally.delivered for tally in tallies) / len(tallies)
            if tallies
            else 0.0
        ),
        average_thinking_ms=(
            sum(tally.thinking_ms for tally in tallies) / answers
            if answers
            else 0.0
        ),
        errors=sum(tally.errors for tally in tallies),
        timeouts=sum(tally.timeouts for tally in tallies),
    )


def default_workers() -> int:
    """One worker per processor but one (the window needs it), 1 to 8.

    >>> 1 <= default_workers() <= MOST_WORKERS
    True
    """
    processors = os.cpu_count() or 2
    return max(1, min(processors - 1, MOST_WORKERS))


def start_worker(signal: StopSignal, log_settings: LogSettings | None) -> None:
    """Prepare a worker process: keep the stop signal, set up logging.

    A spawned worker starts with logging switched off, so without this
    an error in it (see :func:`play_series_match`) would vanish.
    """
    _worker_stop_signal[:] = [signal]
    if log_settings is not None:
        configure_logging(log_settings)


def _process_pool(
    workers: int, signal: StopSignal, log_settings: LogSettings | None
) -> Executor:
    """Worker processes started fresh (spawn), set up by start_worker."""
    context = multiprocessing.get_context("spawn")
    return ProcessPoolExecutor(
        workers,
        mp_context=context,
        initializer=start_worker,
        initargs=(signal, log_settings),
    )


class SeriesRun:
    """Plays the jobs of a series in parallel and hands over the results.

    Nothing here ever waits: :meth:`start` and :meth:`stop` return at once,
    and :meth:`poll` returns whatever has finished since the last call, so
    the window can call it from its event loop.
    """

    def __init__(
        self,
        jobs: Sequence[SeriesJob],
        workers: int | None = None,
        executor_factory: Callable[[int], Executor] | None = None,
        log_settings: LogSettings | None = None,
    ) -> None:
        """Prepare a series; nothing runs until :meth:`start`.

        Args:
            jobs: The matches to play.
            workers: How many matches run at once (default: see
                :func:`default_workers`).
            executor_factory: Builds the executor for ``workers``; worker
                processes by default (tests may pass a thread pool).
            log_settings: How the worker processes log (default: they
                keep logging switched off).
        """
        self.jobs = list(jobs)
        self.total = len(self.jobs)
        self.finished = 0
        self.failures: list[str] = []
        self.stopped = False
        self._workers = workers if workers is not None else default_workers()
        # Set by stop(): running matches end after their current turn.
        self._stop_signal = multiprocessing.get_context("spawn").Event()
        self._executor_factory = executor_factory or (
            lambda count: _process_pool(count, self._stop_signal, log_settings)
        )
        self._executor: Executor | None = None
        self._futures: list[Future[SeriesMatchResult]] = []
        self._done: queue.Queue[Future[SeriesMatchResult]] = queue.Queue()
        # Counted when taken out of the queue: a future is marked done a
        # moment before its result reaches the queue.
        self._collected = 0
        self._lock = threading.Lock()

    @property
    def is_running(self) -> bool:
        """Whether a match is still being played or waits to be polled."""
        with self._lock:
            return self._collected < len(self._futures)

    def start(self) -> None:
        """Hand every job to the workers."""
        executor = self._executor_factory(self._workers)
        self._executor = executor
        with self._lock:
            for job in self.jobs:
                future = executor.submit(play_series_match, job)
                self._futures.append(future)
        for future in list(self._futures):
            future.add_done_callback(self._done.put)

    def poll(self) -> list[SeriesMatchResult]:
        """The results finished since the last call (never waits)."""
        results: list[SeriesMatchResult] = []
        while True:
            try:
                future = self._done.get_nowait()
            except queue.Empty:
                break
            with self._lock:
                self._collected += 1
            if future.cancelled():
                continue
            self.finished += 1
            error = future.exception()
            if error is None:
                results.append(future.result())
            else:
                logger.warning("a series match failed: %s", error)
                self.failures.append(f"{type(error).__name__}: {error}")
        if not self.is_running:
            self._release_executor()
        return results

    def stop(self) -> None:
        """Cancel waiting matches and end running ones; never waits.

        Running matches end after their current turn.
        """
        self.stopped = True
        self._stop_signal.set()
        with self._lock:
            for future in self._futures:
                future.cancel()
        self._release_executor()

    def _release_executor(self) -> None:
        """Let the workers end once their current match is done."""
        executor, self._executor = self._executor, None
        if executor is not None:
            executor.shutdown(wait=False, cancel_futures=True)
