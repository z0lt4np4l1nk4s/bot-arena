"""The History page: saved duels and solo runs, in two views.

A Duel / Solo switch chooses the view. Matches can be sorted by clicking
a column header, filtered by bot, opened in the viewer with a double
click and deleted. In the Solo view the run that holds its seed's
record is marked with a star.
"""

import tkinter as tk
from collections.abc import Callable, Sequence
from datetime import datetime
from tkinter import ttk
from typing import Final

from arena.gui.dialogs import ask_yes_no
from arena.gui.history_table import (
    ACTIONS,
    DUEL_COLUMNS,
    PERIODS,
    SOLO_COLUMNS,
    bot_names,
    duel_row,
    filter_summaries,
    record_match_ids,
    solo_row,
    sort_summaries,
    winner_tag,
    within_period,
)
from arena.gui.theme import MIDNIGHT
from arena.gui.widgets import AutoScrollbar, SegmentedSwitch
from arena.model.state import ModeKind
from arena.rules import DEFAULT_RULES
from arena.storage.records import MatchSummary, RecordedMatch
from arena.storage.repository import MatchRepository

ALL_BOTS: Final = "All bots"
DUEL: Final = "Duel"
SOLO: Final = "Solo"
HEADINGS: Final = {
    "date": ("Date", 120),
    "blue": ("Blue", 140),
    "red": ("Red", 140),
    "bot": ("Bot", 160),
    "result": ("Result", 170),
    "turns": ("Turns", 160),
    "seed": ("Seed", 90),
    "record": ("", 90),
    "open": ("", 44),
    "delete": ("", 44),
}
# The columns that take the extra width.
STRETCHED: Final = frozenset({"result", "turns"})


class HistoryTab(ttk.Frame):
    """Lists the matches in the history and acts on the selected one."""

    def __init__(
        self,
        master: tk.Misc,
        repository: MatchRepository,
        on_open: Callable[[RecordedMatch], None],
        on_delete: Callable[[int], None],
        *,
        clock: Callable[[], datetime] = datetime.now,
    ) -> None:
        """Create the page and show the history.

        Args:
            master: The parent widget.
            repository: The match history.
            on_open: Called with a loaded match to show it.
            on_delete: Called with the id of a deleted match.
            clock: Tells the time, for short dates and the date filter.
        """
        super().__init__(master, padding=24)
        self.repository = repository
        self.on_open = on_open
        self.on_delete = on_delete
        self.clock = clock
        self._sort_column = "date"
        self._descending = True
        self._ids: dict[str, int] = {}
        self._build_bar()
        self._build_tables()
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self.refresh()

    @property
    def table(self) -> ttk.Treeview:
        """The table of the shown view."""
        if self.mode_switch.selected == SOLO:
            return self.solo_table
        return self.duel_table

    def refresh(self) -> None:
        """Read the history again, keeping the view, sorting and filter."""
        summaries = self.repository.list_matches()
        self.bot_combo.configure(values=[ALL_BOTS, *bot_names(summaries)])
        if self.bot_combo.get() not in self.bot_combo.cget("values"):
            self.bot_combo.set(ALL_BOTS)
        solo = self.mode_switch.selected == SOLO
        columns = SOLO_COLUMNS if solo else DUEL_COLUMNS
        if self._sort_column not in columns or self._sort_column == "record":
            self._sort_column, self._descending = "date", True
        mode = ModeKind.SOLO if solo else ModeKind.DUEL
        now, period = self.clock(), self.date_combo.get()
        recent = [
            summary
            for summary in summaries
            if within_period(summary.played_at, period, now)
        ]
        shown = sort_summaries(
            filter_summaries(recent, mode, self._bot()),
            self._sort_column,
            self._descending,
        )
        if solo:
            records = self.repository.solo_records()
            self._fill_solo(shown, record_match_ids(summaries, records))
        else:
            self._fill_duels(shown)

    def sort_by(self, column: str) -> None:
        """Sort by ``column``; sorting by it again reverses the order."""
        if column == self._sort_column:
            self._descending = not self._descending
        else:
            self._sort_column, self._descending = column, False
        self.refresh()

    def act_on_cell(self, item: str, column: str) -> None:
        """Open or delete the row ``item`` from its action columns."""
        if column not in ACTIONS:
            return
        self.table.selection_set(item)
        if column == "open":
            self.open_selected()
        else:
            self.delete_selected()

    def open_selected(self) -> None:
        """Show the selected match in the viewer."""
        match_id = self._selected_id()
        if match_id is not None:
            self.on_open(self.repository.load_match(match_id))

    def delete_selected(self) -> None:
        """Delete the selected match after asking the user."""
        match_id = self._selected_id()
        if match_id is None:
            return
        if not ask_yes_no(
            self, "Delete match", "Delete the selected match from the history?"
        ):
            return
        self.repository.delete_match(match_id)
        self.on_delete(match_id)
        self.refresh()

    def _build_bar(self) -> None:
        """The Duel / Solo switch, the bot filter and the buttons."""
        bar = ttk.Frame(self)
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        self.mode_switch = SegmentedSwitch(bar, [DUEL, SOLO], self._on_mode)
        self.mode_switch.pack(side="left")
        self.date_combo = ttk.Combobox(
            bar, state="readonly", width=14, values=list(PERIODS)
        )
        self.date_combo.set(PERIODS[0])
        self.date_combo.pack(side="right")
        self.bot_combo = ttk.Combobox(bar, state="readonly", width=22)
        self.bot_combo.set(ALL_BOTS)
        self.bot_combo.pack(side="right", padx=8)
        for combo in (self.bot_combo, self.date_combo):
            combo.bind("<<ComboboxSelected>>", lambda _event: self.refresh())

    def _build_tables(self) -> None:
        """One table per view, in the same place; one is shown at a time."""
        self._duel_frame, self.duel_table = self._table(DUEL_COLUMNS)
        for tag, colour in (
            ("blue", MIDNIGHT.blue_light),
            ("red", MIDNIGHT.red_light),
            ("draw", MIDNIGHT.muted),
        ):
            self.duel_table.tag_configure(tag, foreground=colour)
        self.duel_table.tag_configure("hover", background=MIDNIGHT.hover)
        self._solo_frame, self.solo_table = self._table(SOLO_COLUMNS)
        self.solo_table.tag_configure("hover", background=MIDNIGHT.hover)
        self._solo_frame.grid_remove()

    def _table(self, columns: Sequence[str]) -> tuple[ttk.Frame, ttk.Treeview]:
        """A sortable table with a scrollbar, gridded under the bar."""
        frame = ttk.Frame(self)
        frame.grid(row=1, column=0, sticky="nsew")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        table = ttk.Treeview(
            frame, columns=list(columns), show="headings", selectmode="browse"
        )
        for column in columns:
            heading, width = HEADINGS[column]
            if column in {"record", *ACTIONS}:
                table.heading(column, text=heading)
            else:
                table.heading(
                    column, text=heading, command=self._make_sorter(column)
                )
            table.column(
                column,
                width=width,
                stretch=column in STRETCHED,
                anchor="center" if column in ACTIONS else "w",
            )
        scrollbar = AutoScrollbar(
            frame, orient="vertical", command=table.yview
        )
        table.configure(yscrollcommand=scrollbar.set)
        table.grid(row=0, column=0, sticky="nsew")
        scrollbar.grid(row=0, column=1, sticky="ns")
        table.bind("<Double-1>", lambda _event: self.open_selected())
        table.bind("<Return>", lambda _event: self.open_selected())
        table.bind("<ButtonRelease-1>", self._on_click)
        table.bind("<Motion>", self._on_motion)
        table.bind("<Leave>", lambda _event: self.hover("", ""))
        return frame, table

    def hover(self, item: str, column: str) -> None:
        """Light up the row under the mouse; a hand over its actions."""
        table = self.table
        for row in table.tag_has("hover"):
            tags = [tag for tag in table.item(row, "tags") if tag != "hover"]
            table.item(row, tags=tags)
        if item:
            table.item(item, tags=[*table.item(item, "tags"), "hover"])
        table.configure(cursor="hand2" if column in ACTIONS else "")

    def _on_motion(self, event: "tk.Event[ttk.Treeview]") -> None:
        """The mouse moved over the table."""
        table = self.table
        item = table.identify_row(event.y)
        number = table.identify_column(event.x)
        columns = list(table["columns"])
        index = int(number[1:]) - 1 if number.startswith("#") else -1
        column = columns[index] if 0 <= index < len(columns) else ""
        self.hover(item, column if item else "")

    def _on_click(self, event: "tk.Event[ttk.Treeview]") -> None:
        """A click on ▶ or ✕ opens or deletes that row."""
        table = self.table
        item = table.identify_row(event.y)
        number = table.identify_column(event.x)
        if not item or not number.startswith("#"):
            return
        index = int(number[1:]) - 1
        columns = list(table["columns"])
        if 0 <= index < len(columns):
            self.act_on_cell(item, columns[index])

    def _on_mode(self, option: str) -> None:
        """Show the other view."""
        if option == SOLO:
            self._duel_frame.grid_remove()
            self._solo_frame.grid()
        else:
            self._solo_frame.grid_remove()
            self._duel_frame.grid()
        self.refresh()

    def _make_sorter(self, column: str) -> Callable[[], None]:
        """A header callback that sorts by ``column`` (a closure)."""

        def sort() -> None:
            self.sort_by(column)

        return sort

    def _fill_duels(self, summaries: list[MatchSummary]) -> None:
        """Show ``summaries`` in the duel table, coloured by the winner."""
        now = self.clock()
        self._clear(self.duel_table)
        for summary in summaries:
            item = self.duel_table.insert(
                "",
                "end",
                values=duel_row(summary, now),
                tags=[winner_tag(summary)],
            )
            self._remember(item, summary)

    def _fill_solo(
        self, summaries: list[MatchSummary], holders: set[int]
    ) -> None:
        """Show ``summaries`` in the solo table, marking record holders."""
        now = self.clock()
        # The page has no rules of its own; saved runs use the defaults.
        crystals = DEFAULT_RULES.crystals_per_bot
        self._clear(self.solo_table)
        for summary in summaries:
            is_record = summary.match_id in holders
            item = self.solo_table.insert(
                "", "end", values=solo_row(summary, is_record, crystals, now)
            )
            self._remember(item, summary)

    def _clear(self, table: ttk.Treeview) -> None:
        """Empty ``table`` and forget its rows' matches."""
        table.delete(*table.get_children())
        self._ids = {}

    def _remember(self, item: str, summary: MatchSummary) -> None:
        """Remember which match a row shows."""
        if summary.match_id is not None:
            self._ids[item] = summary.match_id

    def _selected_id(self) -> int | None:
        """The id of the selected match, if any."""
        for item in self.table.selection():
            return self._ids.get(item)
        return None

    def _bot(self) -> str | None:
        """The bot filter; ``None`` for all bots."""
        chosen = self.bot_combo.get()
        return None if chosen == ALL_BOTS else chosen
