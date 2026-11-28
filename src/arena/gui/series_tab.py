"""The Series tab: two bots play many duels in parallel.

The tab starts a :class:`~arena.runtime.series.SeriesRun` and the window
calls :meth:`SeriesTab.poll` regularly; nothing here waits for the
matches. A finished series is saved; a stopped one is only shown.
"""

import random
import tkinter as tk
from collections.abc import Callable
from datetime import datetime
from tkinter import ttk
from typing import Final

from arena.bots.source import BotSource
from arena.gui.formatting import bot_label
from arena.gui.play_tab import parse_seed
from arena.gui.theme import HEADING_FONT, MIDNIGHT
from arena.runtime.series import SeriesMatchResult, SeriesRun, summarize
from arena.storage.records import BotSummary, SeriesSummary
from arena.storage.repository import MatchRepository

FEWEST_MATCHES: Final = 10
MOST_MATCHES: Final = 200
DEFAULT_MATCHES: Final = 20
DEFAULT_FIRST: Final = "Hard (built-in)"
DEFAULT_SECOND: Final = "Medium (built-in)"
RANDOM_SEED_LIMIT: Final = 1_000_000
DATE_FORMAT: Final = "%Y-%m-%d %H:%M"
ERROR_COLOUR: Final = MIDNIGHT.error
INFO_COLOUR: Final = MIDNIGHT.success
RESULT_COLUMNS: Final = (
    ("bot", "Bot", 140),
    ("wins", "Wins", 60),
    ("losses", "Losses", 60),
    ("draws", "Draws", 60),
    ("win_percent", "Win %", 60),
    ("delivered", "Avg delivered", 100),
    ("thinking", "Avg ms", 70),
    ("errors", "Errors", 60),
    ("timeouts", "Timeouts", 70),
)
HISTORY_COLUMNS: Final = (
    ("date", "Date", 130),
    ("first", "First", 140),
    ("second", "Second", 140),
    ("matches", "Matches", 70),
    ("seed", "Start seed", 80),
    ("result", "Wins : wins (draws)", 150),
)

CreateSeries = Callable[[BotSource, BotSource, int, int], SeriesRun]


def parse_match_count(text: str) -> int:
    """Read the number of matches of a series.

    >>> parse_match_count(" 20 ")
    20
    >>> parse_match_count("21")
    Traceback (most recent call last):
    ...
    ValueError: the number of matches must be an even number from 10 to 200

    Raises:
        ValueError: If it is not an even whole number from 10 to 200.
    """
    message = (
        f"the number of matches must be an even number from "
        f"{FEWEST_MATCHES} to {MOST_MATCHES}"
    )
    stripped = text.strip()
    if not (stripped.isascii() and stripped.isdigit()):
        raise ValueError(message)
    matches = int(stripped)
    if not FEWEST_MATCHES <= matches <= MOST_MATCHES or matches % 2:
        raise ValueError(message)
    return matches


class SeriesTab(ttk.Frame):
    """Settings, progress and results of a series, and saved series."""

    def __init__(
        self,
        master: tk.Misc,
        list_bots: Callable[[], list[BotSource]],
        create_series: CreateSeries,
        repository: MatchRepository,
    ) -> None:
        """Create the tab.

        Args:
            master: The parent widget.
            list_bots: Returns every bot that can play.
            create_series: Builds a series run for two bots, a number of
                matches and a start seed.
            repository: Where finished series are saved.
        """
        super().__init__(master, padding=12)
        self.list_bots = list_bots
        self.create_series = create_series
        self.repository = repository
        self._sources: dict[str, BotSource] = {}
        self._run: SeriesRun | None = None
        self._results: list[SeriesMatchResult] = []
        self._names = ("", "")
        self._start_seed = 0
        self._started_at = datetime.now()
        self._build()
        self.refresh_bots()
        self._new_random_seed()
        self._set_running(False)
        self.refresh_history()

    @property
    def is_running(self) -> bool:
        """Whether a series is being played."""
        return self._run is not None

    def refresh_bots(self) -> None:
        """Read the list of bots again, keeping the current choices."""
        self._sources = {bot_label(s): s for s in self.list_bots()}
        labels = list(self._sources)
        for combo, default in (
            (self.first_combo, DEFAULT_FIRST),
            (self.second_combo, DEFAULT_SECOND),
        ):
            combo.configure(values=labels)
            if combo.get() not in self._sources:
                combo.set(default if default in self._sources else "")

    def refresh_history(self) -> None:
        """Show the saved series, newest first."""
        self.history_table.delete(*self.history_table.get_children())
        for summary in self.repository.list_series():
            first, second = summary.first, summary.second
            self.history_table.insert(
                "",
                "end",
                values=(
                    summary.played_at.strftime(DATE_FORMAT),
                    first.name,
                    second.name,
                    summary.matches,
                    summary.start_seed,
                    f"{first.wins} : {second.wins} ({first.draws})",
                ),
            )

    def poll(self) -> None:
        """Take finished matches and update the view (never waits)."""
        run = self._run
        if run is None:
            return
        self._results.extend(run.poll())
        self._show_progress(run)
        summary = self._summary(stopped=run.stopped)
        self._show_results(summary)
        if not run.is_running:
            self._finish(run, summary)

    def stop(self) -> None:
        """Stop the series; matches already running finish first."""
        if self._run is not None:
            self._run.stop()
            self._show_message("Stopping...", INFO_COLOUR)

    def _build(self) -> None:
        """Settings on top, then progress, results and saved series."""
        settings = ttk.Frame(self)
        settings.pack(fill="x")
        self.first_combo = self._bot_choice(settings, "First bot", 0)
        self.second_combo = self._bot_choice(settings, "Second bot", 1)
        ttk.Label(settings, text="Matches").grid(row=2, column=0, sticky="w")
        self.matches_spinbox = ttk.Spinbox(
            settings,
            from_=FEWEST_MATCHES,
            to=MOST_MATCHES,
            increment=2,
            width=8,
        )
        self.matches_spinbox.set(str(DEFAULT_MATCHES))
        self.matches_spinbox.grid(row=2, column=1, sticky="w", pady=3)
        ttk.Label(settings, text="Start seed").grid(
            row=3, column=0, sticky="w"
        )
        self.seed_entry = ttk.Entry(settings, width=16)
        self.seed_entry.grid(row=3, column=1, sticky="w", pady=3)
        self.random_button = ttk.Button(
            settings, text="Random", command=self._new_random_seed
        )
        self.random_button.grid(row=3, column=2, sticky="w", padx=6)
        buttons = ttk.Frame(self)
        buttons.pack(fill="x", pady=8)
        self.start_button = ttk.Button(
            buttons, text="Start series", command=self._start
        )
        self.start_button.pack(side="left")
        self.stop_button = ttk.Button(buttons, text="Stop", command=self.stop)
        self.stop_button.pack(side="left", padx=6)
        self.progress = ttk.Progressbar(buttons, length=260, maximum=1)
        self.progress.pack(side="left", padx=12)
        self.progress_label = ttk.Label(buttons, text="")
        self.progress_label.pack(side="left")
        self.message_label = ttk.Label(self, wraplength=700)
        self.message_label.pack(fill="x")
        self.results_table = _table(self, RESULT_COLUMNS, height=2)
        self.results_table.pack(fill="x", pady=8)
        ttk.Label(self, text="Saved series", font=HEADING_FONT).pack(
            anchor="w", pady=(8, 4)
        )
        self.history_table = _table(self, HISTORY_COLUMNS, height=8)
        self.history_table.pack(fill="both", expand=True)

    def _bot_choice(
        self, parent: ttk.Frame, title: str, row: int
    ) -> ttk.Combobox:
        """A labelled drop-down list of bots."""
        ttk.Label(parent, text=title).grid(row=row, column=0, sticky="w")
        combo = ttk.Combobox(parent, state="readonly", width=30)
        combo.grid(row=row, column=1, columnspan=2, sticky="w", pady=3)
        return combo

    def _new_random_seed(self) -> None:
        """Fill the seed field with a random seed."""
        self.seed_entry.delete(0, "end")
        self.seed_entry.insert(0, str(random.randrange(RANDOM_SEED_LIMIT)))

    def _start(self) -> None:
        """Check the settings and start the series."""
        if self._run is not None:
            return
        try:
            matches = parse_match_count(self.matches_spinbox.get())
            seed = parse_seed(self.seed_entry.get())
        except ValueError as error:
            self._show_message(f"Cannot start: {error}.", ERROR_COLOUR)
            return
        first = self._sources.get(self.first_combo.get())
        second = self._sources.get(self.second_combo.get())
        if first is None or second is None:
            self._show_message("Choose both bots.", ERROR_COLOUR)
            return
        second_name = second.name
        if second_name == first.name:
            second_name = f"{second.name} (second)"
        self._names = (first.name, second_name)
        self._start_seed = seed
        self._started_at = datetime.now()
        self._results = []
        run = self.create_series(first, second, matches, seed)
        run.start()
        self._run = run
        self.progress.configure(maximum=run.total, value=0)
        self._show_progress(run)
        self._show_results(self._summary(stopped=False))
        self._show_message(f"Playing {matches} matches...", INFO_COLOUR)
        self._set_running(True)

    def _summary(self, *, stopped: bool) -> SeriesSummary:
        """The statistics of the matches finished so far."""
        first, second = self._names
        return summarize(
            self._results,
            first,
            second,
            self._start_seed,
            self._started_at,
            stopped=stopped,
        )

    def _finish(self, run: SeriesRun, summary: SeriesSummary) -> None:
        """The series ended: save it unless it was stopped or incomplete."""
        self._run = None
        self._set_running(False)
        problems = (
            f" {len(run.failures)} matches failed." if run.failures else ""
        )
        if run.failures and not run.stopped:
            # Not every seed was played from both sides: not a fair result.
            self._show_message(
                f"The series is not saved:{problems}", ERROR_COLOUR
            )
            return
        if run.stopped:
            self._show_message(
                f"The series was stopped after {summary.matches} matches "
                f"and not saved.{problems}",
                INFO_COLOUR,
            )
            return
        self.repository.save_series(summary)
        self.refresh_history()
        self._show_message("Series finished and saved.", INFO_COLOUR)

    def _show_progress(self, run: SeriesRun) -> None:
        """The progress bar and the "12 / 20 matches" text."""
        self.progress.configure(value=run.finished)
        self.progress_label.configure(
            text=f"{run.finished} / {run.total} matches"
        )

    def _show_results(self, summary: SeriesSummary) -> None:
        """One row per bot."""
        self.results_table.delete(*self.results_table.get_children())
        for bot in (summary.first, summary.second):
            self.results_table.insert("", "end", values=_result_row(bot))

    def _set_running(self, running: bool) -> None:
        """Allow starting only when no series is running."""
        self.start_button.state(["disabled" if running else "!disabled"])
        self.stop_button.state(["!disabled" if running else "disabled"])

    def _show_message(self, message: str, colour: str) -> None:
        """Show a note under the buttons."""
        self.message_label.configure(text=message, foreground=colour)


def _result_row(bot: BotSummary) -> tuple[object, ...]:
    """The cells of one bot's results."""
    return (
        bot.name,
        bot.wins,
        bot.losses,
        bot.draws,
        f"{bot.win_percent:.0f}",
        f"{bot.average_delivered:.1f}",
        f"{bot.average_thinking_ms:.1f}",
        bot.errors,
        bot.timeouts,
    )


def _table(
    parent: tk.Misc,
    columns: tuple[tuple[str, str, int], ...],
    height: int,
) -> ttk.Treeview:
    """A table with the given (name, heading, width) columns."""
    table = ttk.Treeview(
        parent,
        columns=[name for name, _, _ in columns],
        show="headings",
        height=height,
    )
    for name, heading, width in columns:
        table.heading(name, text=heading)
        table.column(name, width=width, stretch=False)
    return table
