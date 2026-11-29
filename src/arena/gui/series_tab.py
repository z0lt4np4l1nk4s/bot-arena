"""The Series page: two bots play many duels in parallel.

The page starts a :class:`~arena.runtime.series.SeriesRun` and the window
calls :meth:`SeriesTab.poll` regularly; nothing here waits for the
matches. A finished series is saved; a stopped one is only shown. The
result is one card per bot; the series history lists the saved series.
"""

import random
import tkinter as tk
from collections.abc import Callable
from datetime import datetime
from tkinter import ttk
from typing import Final, Literal

from arena.bots.source import BotSource
from arena.gui.dialogs import ask_yes_no
from arena.gui.formatting import (
    bot_result_detail,
    broken_bot_message,
    choice_label,
    series_result_text,
)
from arena.gui.history_table import short_date
from arena.gui.play_tab import SEED_DIGITS, parse_seed
from arena.gui.rounded import RoundedButton, RoundedPanel
from arena.gui.table_actions import RowActions
from arena.gui.theme import (
    BODY_FONT,
    HEADING_FONT,
    MIDNIGHT,
    SIDE_COLOURS,
    SIDE_LIGHT_COLOURS,
    SMALL_FONT,
)
from arena.gui.widgets import Card, accept_only_digits
from arena.model.side import Side
from arena.runtime.series import SeriesMatchResult, SeriesRun, summarize
from arena.storage.records import BotSummary, SeriesSummary
from arena.storage.repository import MatchRepository

FEWEST_MATCHES: Final = 10
MOST_MATCHES: Final = 200
DEFAULT_MATCHES: Final = 20
DEFAULT_FIRST: Final = "Hard (built-in)"
DEFAULT_SECOND: Final = "Medium (built-in)"
RANDOM_SEED_LIMIT: Final = 1_000_000
HISTORY_COLUMNS: Final = (
    ("date", "Date", 120),
    ("first", "First", 150),
    ("second", "Second", 150),
    ("matches", "Matches", 80),
    ("seed", "Start seed", 100),
    ("result", "Result", 160),
    ("rerun", "", 44),
    ("delete", "", 44),
)
RERUN_SYMBOL: Final = "↻"
DELETE_SYMBOL: Final = "✕"
# Series saved before both copies kept the same name.
SECOND_COPY: Final = " (second)"
EMPTY_TITLE: Final = "No series shown yet"
EMPTY_HINT: Final = (
    "Run a series, or pick one from the history below to see who won."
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


class SeriesResultCard(Card):
    """One bot's result: its name and the details.

    The wins are shown between the two cards, like the viewer's score.
    """

    def __init__(self, master: tk.Misc, side: Side) -> None:
        """Create an empty card.

        Args:
            master: The parent widget.
            side: Blue for the first bot (left), Red for the second.
        """
        first = side is Side.BLUE
        super().__init__(
            master,
            stripe=SIDE_COLOURS[side],
            stripe_side="left" if first else "right",
        )
        anchor: Literal["w", "e"] = "w" if first else "e"
        self.name_label = tk.Label(
            self.body,
            font=HEADING_FONT,
            background=MIDNIGHT.surface,
            foreground=SIDE_LIGHT_COLOURS[side],
            anchor=anchor,
        )
        self.name_label.pack(fill="x")
        self.detail_label = tk.Label(
            self.body,
            font=SMALL_FONT,
            background=MIDNIGHT.surface,
            foreground=MIDNIGHT.muted,
            anchor=anchor,
        )
        self.detail_label.pack(fill="x")

    def show(self, bot: BotSummary | None) -> None:
        """Show ``bot``'s result, or nothing."""
        self.name_label.configure(text="" if bot is None else bot.name)
        self.detail_label.configure(
            text="" if bot is None else bot_result_detail(bot)
        )


class SeriesTab(ttk.Frame):
    """Settings, progress and results of a series, and the series history."""

    def __init__(
        self,
        master: tk.Misc,
        list_bots: Callable[[], list[BotSource]],
        create_series: CreateSeries,
        repository: MatchRepository,
    ) -> None:
        """Create the page.

        Args:
            master: The parent widget.
            list_bots: Returns every bot that can play.
            create_series: Builds a series run for two bots, a number of
                matches and a start seed.
            repository: Where finished series are saved.
        """
        super().__init__(master, padding=24)
        self.list_bots = list_bots
        self.create_series = create_series
        self.repository = repository
        self._sources: dict[str, BotSource] = {}
        self._run: SeriesRun | None = None
        self._results: list[SeriesMatchResult] = []
        self._names = ("", "")
        self._start_seed = 0
        self._started_at = datetime.now()
        self._saved: dict[str, SeriesSummary] = {}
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
        self._sources = {choice_label(s): s for s in self.list_bots()}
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
        self._saved = {}
        now = datetime.now()
        for summary in self.repository.list_series():
            item = self.history_table.insert(
                "",
                "end",
                values=(
                    short_date(summary.played_at, now),
                    summary.first.name,
                    summary.second.name,
                    summary.matches,
                    summary.start_seed,
                    series_result_text(summary),
                    RERUN_SYMBOL,
                    DELETE_SYMBOL,
                ),
            )
            self._saved[item] = summary

    def show_saved(self, summary: SeriesSummary) -> None:
        """Show a series' result: both cards and the wins between them."""
        if not self.result_row.winfo_manager():
            self.empty_note.pack_forget()
            self.result_row.pack(fill="x")
        first, second = self.result_cards
        first.show(summary.first)
        second.show(summary.second)
        self.score_label.configure(
            text=f"{summary.first.wins} : {summary.second.wins}"
        )

    def poll(self) -> None:
        """Take finished matches and update the view (never waits)."""
        run = self._run
        if run is None:
            return
        self._results.extend(run.poll())
        self._show_progress(run)
        summary = self._summary(stopped=run.stopped)
        self.show_saved(summary)
        if not run.is_running:
            self._finish(run, summary)

    def stop(self) -> None:
        """Stop the series; matches already running finish first."""
        if self._run is not None:
            self._run.stop()
            self._show_message("Stopping...", "Success.TLabel")

    def _build(self) -> None:
        """Settings, progress, results and the series history."""
        self._build_settings()
        progress = ttk.Frame(self)
        progress.pack(fill="x", pady=(14, 0))
        # In this row, not next to the settings: a narrow window has no
        # room left there.
        self.start_button = RoundedButton(
            progress, "Run series", self._start, kind="accent"
        )
        self.start_button.pack(side="left", padx=(0, 12))
        self.progress = ttk.Progressbar(progress, maximum=1)
        self.progress.pack(side="left", fill="x", expand=True)
        self.progress_label = ttk.Label(progress, style="Muted.TLabel")
        self.progress_label.pack(side="left", padx=12)
        self.stop_button = RoundedButton(
            progress, "Stop", self.stop, kind="ghost"
        )
        self.stop_button.pack(side="left")
        self.message_label = ttk.Label(self, wraplength=700)
        self.message_label.pack(fill="x", pady=(6, 0))
        self._build_result()
        self.history_heading = ttk.Label(
            self, text="Series history", style="Heading.TLabel"
        )
        self.history_heading.pack(anchor="w", pady=(20, 6))
        self.history_table = _table(self, HISTORY_COLUMNS)
        self.history_table.pack(fill="both", expand=True)
        self.history_table.bind("<<TreeviewSelect>>", self._on_history_select)
        self.row_actions = RowActions(
            self.history_table,
            {
                "rerun": ("Run this series again", self._rerun_item),
                "delete": ("Delete this series", self._delete_item),
            },
        )

    def _build_result(self) -> None:
        """The first bot's card, the wins, the second bot's card.

        Until a series is run or picked, a short note stands in their
        place instead of two empty cards.
        """
        area = ttk.Frame(self)
        area.pack(fill="x", pady=(10, 0))
        self.empty_note = RoundedPanel(area, fill=MIDNIGHT.surface, padding=20)
        self.empty_note.pack(fill="x")
        for text, font_name, colour in (
            (EMPTY_TITLE, HEADING_FONT, MIDNIGHT.text),
            (EMPTY_HINT, BODY_FONT, MIDNIGHT.muted),
        ):
            tk.Label(
                self.empty_note.inner,
                text=text,
                font=font_name,
                background=MIDNIGHT.surface,
                foreground=colour,
            ).pack(anchor="w")
        cards = ttk.Frame(area)
        self.result_row = cards
        self.result_cards = (
            SeriesResultCard(cards, Side.BLUE),
            SeriesResultCard(cards, Side.RED),
        )
        self.result_cards[0].grid(row=0, column=0, sticky="nsew")
        self.result_cards[1].grid(row=0, column=2, sticky="nsew")
        middle = ttk.Frame(cards)
        middle.grid(row=0, column=1, padx=24)
        self.score_label = ttk.Label(middle, style="Score.TLabel")
        self.score_label.pack()
        self.score_caption = ttk.Label(
            middle, text="wins", style="Small.TLabel"
        )
        self.score_caption.pack()
        for column in (0, 2):
            cards.columnconfigure(column, weight=1, uniform="cards")

    def _build_settings(self) -> None:
        """Both bots, the number of matches, the seed and the Run button."""
        settings = ttk.Frame(self)
        settings.pack(fill="x")
        first = Card(settings, "First bot")
        first.pack(side="left", padx=(0, 10))
        self.first_combo = _bot_combo(first.body)
        second = Card(settings, "Second bot")
        second.pack(side="left", padx=(0, 10))
        self.second_combo = _bot_combo(second.body)
        matches = Card(settings, "Matches")
        matches.pack(side="left", padx=(0, 10))
        self.matches_spinbox = ttk.Spinbox(
            matches.body,
            from_=FEWEST_MATCHES,
            to=MOST_MATCHES,
            increment=2,
            width=6,
        )
        self.matches_spinbox.set(str(DEFAULT_MATCHES))
        self.matches_spinbox.pack()
        seed = Card(settings, "Start seed")
        seed.pack(side="left", padx=(0, 10))
        self.seed_entry = ttk.Entry(seed.body, width=12)
        accept_only_digits(self.seed_entry, SEED_DIGITS)
        self.seed_entry.pack(side="left")
        self.random_button = RoundedButton(
            seed.body,
            "Random",
            self._new_random_seed,
            kind="ghost",
            background=MIDNIGHT.surface,
        )
        self.random_button.pack(side="left", padx=(6, 0))
        self.settings_cards = (first, second, matches, seed)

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
            self._show_message(f"Cannot start: {error}.", "Error.TLabel")
            return
        first = self._sources.get(self.first_combo.get())
        second = self._sources.get(self.second_combo.get())
        if first is None or second is None:
            self._show_message("Choose both bots.", "Error.TLabel")
            return
        broken = broken_bot_message([first, second])
        if broken is not None:
            self._show_message(broken, "Error.TLabel")
            return
        # The statistics go by first and second, not by name, so the
        # same bot on both sides keeps its name twice.
        self._names = (first.name, second.name)
        self._start_seed = seed
        self._started_at = datetime.now()
        self._results = []
        run = self.create_series(first, second, matches, seed)
        run.start()
        self._run = run
        self.progress.configure(maximum=run.total, value=0)
        self._show_progress(run)
        self.show_saved(self._summary(stopped=False))
        self._show_message(f"Playing {matches} matches...", "Success.TLabel")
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
                f"The series is not saved:{problems}", "Error.TLabel"
            )
            return
        if run.stopped:
            self._show_message(
                f"The series was stopped after {summary.matches} matches "
                f"and not saved.{problems}",
                "Success.TLabel",
            )
            return
        self.repository.save_series(summary)
        self.refresh_history()
        self._show_message("Series finished and saved.", "Success.TLabel")

    def _show_progress(self, run: SeriesRun) -> None:
        """The progress bar and the "12 / 20 matches" text."""
        self.progress.configure(value=run.finished)
        self.progress_label.configure(
            text=f"{run.finished} / {run.total} matches"
        )

    def rerun(self, summary: SeriesSummary) -> None:
        """Play a saved series again: same bots, matches and seed.

        Only one series runs at a time; while one does, nothing changes.
        """
        if self._run is not None:
            self._show_message(
                "A series is already running; wait for it or stop it.",
                "Error.TLabel",
            )
            return
        by_name = {
            source.name: label for label, source in self._sources.items()
        }
        first = summary.first.name
        second = summary.second.name.removesuffix(SECOND_COPY)
        for name in (first, second):
            if name not in by_name:
                self._show_message(
                    f"{name} no longer exists, so the series cannot run "
                    "again.",
                    "Error.TLabel",
                )
                return
        self.first_combo.set(by_name[first])
        self.second_combo.set(by_name[second])
        self.matches_spinbox.set(str(summary.matches))
        self.seed_entry.delete(0, "end")
        self.seed_entry.insert(0, str(summary.start_seed))
        self._start()

    def _rerun_item(self, item: str) -> None:
        """↻ was clicked on a saved series."""
        summary = self._saved.get(item)
        if summary is not None:
            self.rerun(summary)

    def _delete_item(self, item: str) -> None:
        """✕ was clicked on a saved series: delete it after asking."""
        summary = self._saved.get(item)
        if summary is None or summary.series_id is None:
            return
        question = (
            f"Delete the series {summary.first.name} against "
            f"{summary.second.name}?"
        )
        if not ask_yes_no(self, "Delete series", question):
            return
        self.repository.delete_series(summary.series_id)
        self.refresh_history()

    def _on_history_select(self, _event: object) -> None:
        """Show the selected saved series in the cards."""
        for item in self.history_table.selection():
            summary = self._saved.get(item)
            if summary is not None:
                self.show_saved(summary)

    def _set_running(self, running: bool) -> None:
        """Allow starting only when no series is running."""
        self.start_button.state(["disabled" if running else "!disabled"])
        if running:
            self.stop_button.pack(side="left")
        else:
            self.stop_button.pack_forget()

    def _show_message(self, message: str, style: str) -> None:
        """Show a note under the progress bar."""
        self.message_label.configure(text=message, style=style)


def _bot_combo(parent: tk.Misc) -> ttk.Combobox:
    """A read-only drop-down list of bots inside a card."""
    combo = ttk.Combobox(parent, state="readonly", width=20)
    combo.pack()
    return combo


def _table(
    parent: tk.Misc, columns: tuple[tuple[str, str, int], ...]
) -> ttk.Treeview:
    """A table with the given (name, heading, width) columns."""
    table = ttk.Treeview(
        parent,
        columns=[name for name, _, _ in columns],
        show="headings",
        selectmode="browse",
        height=8,
    )
    for name, heading, width in columns:
        # Headings line up with their left-aligned values.
        table.heading(name, text=heading, anchor="w")
        table.column(name, width=width, stretch=name == "result")
    return table
