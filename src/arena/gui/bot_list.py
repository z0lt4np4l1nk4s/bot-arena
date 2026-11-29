"""The editor's list of bots: a search field and one rounded row per bot.

Built-in bots come first, marked "built-in", with a copy action; the
user's bots have rename and delete actions. Clicking a row opens it.
"""

import tkinter as tk
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from tkinter import ttk
from typing import Final

from arena.gui.icons import IconButton, IconName, draw_icon
from arena.gui.rounded import RoundedPanel
from arena.gui.theme import BODY_FONT, MIDNIGHT, SMALL_FONT

LIST_WIDTH: Final = 240
SEARCH_ICON_SIZE: Final = 16
NO_MATCH: Final = "No bot matches"


@dataclass(frozen=True)
class BotEntry:
    """One bot in the list."""

    name: str
    builtin: bool


def matching_bots(entries: Sequence[BotEntry], query: str) -> list[BotEntry]:
    """The bots whose name contains ``query``, ignoring case and spaces.

    >>> bots = [BotEntry("Easy", True), BotEntry("my_easy", False)]
    >>> [bot.name for bot in matching_bots(bots, " EASY")]
    ['Easy', 'my_easy']
    """
    wanted = query.strip().casefold()
    return [entry for entry in entries if wanted in entry.name.casefold()]


OpenBot = Callable[[BotEntry], None]
ActOnBot = Callable[[str], None]


class BotRow(RoundedPanel):
    """One bot: its name, a built-in tag and its action icons."""

    def __init__(
        self,
        master: tk.Misc,
        entry: BotEntry,
        actions: dict[str, tuple[IconName, str, Callable[[], None]]],
    ) -> None:
        """Create the row.

        Args:
            master: The parent widget.
            entry: The bot the row shows.
            actions: Icon buttons by key: the icon, the hint and the
                command.
        """
        super().__init__(master, fill=MIDNIGHT.surface, padding=6)
        self.entry = entry
        self.configure(cursor="hand2")
        # The icons are packed first: a long name is cut, not the icons.
        self.buttons: dict[str, IconButton] = {}
        for key, (icon, hint, command) in actions.items():
            button = IconButton(self.inner, icon, command, hint)
            button.pack(side="right")
            self.buttons[key] = button
        self.tag_label = tk.Label(
            self.inner, text="built-in", font=SMALL_FONT, anchor="w"
        )
        if entry.builtin:
            self.tag_label.pack(side="right", padx=(0, 4))
        self.name_label = tk.Label(
            self.inner, text=entry.name, font=BODY_FONT, anchor="w"
        )
        self.name_label.pack(side="left", padx=(4, 6))
        self.set_selected(False)

    def set_selected(self, selected: bool) -> None:
        """Colour the row as the open bot or as a plain row."""
        fill = MIDNIGHT.accent_background if selected else MIDNIGHT.surface
        self.set_fill(fill)
        self.name_label.configure(
            background=fill,
            foreground=MIDNIGHT.accent_text if selected else MIDNIGHT.text,
        )
        self.tag_label.configure(background=fill, foreground=MIDNIGHT.muted)
        for button in self.buttons.values():
            button.set_background(fill)


class BotList(ttk.Frame):
    """Search field, scrolling rows of bots and a hint line."""

    def __init__(
        self,
        master: tk.Misc,
        on_open: OpenBot,
        on_copy: ActOnBot,
        on_rename: ActOnBot,
        on_delete: ActOnBot,
    ) -> None:
        """Create an empty list.

        Args:
            master: The parent widget.
            on_open: Called with the bot whose row was clicked.
            on_copy: Called with a built-in bot's name to copy it.
            on_rename: Called with a user bot's name to rename it.
            on_delete: Called with a user bot's name to delete it.
        """
        super().__init__(master, width=LIST_WIDTH)
        self.on_open = on_open
        self.on_copy = on_copy
        self.on_rename = on_rename
        self.on_delete = on_delete
        self.rows: dict[BotEntry, BotRow] = {}
        self.shown: list[BotEntry] = []
        self._entries: list[BotEntry] = []
        self._selected: BotEntry | None = None
        self.search_variable = tk.StringVar(self)
        self._build()
        self.search_variable.trace_add("write", lambda *_: self._show_rows())

    def set_bots(self, entries: Sequence[BotEntry]) -> None:
        """Show these bots (built-ins first), keeping the search."""
        for row in self.rows.values():
            row.destroy()
        self._entries = list(entries)
        self.rows = {entry: self._make_row(entry) for entry in entries}
        self._show_rows()
        self.select(self._selected)

    def select(self, entry: BotEntry | None) -> None:
        """Highlight the row of the open bot (``None`` for none)."""
        self._selected = entry
        for row_entry, row in self.rows.items():
            row.set_selected(row_entry == entry)

    def _build(self) -> None:
        """The search field, the scrolling rows and the hint line."""
        search = RoundedPanel(self, fill=MIDNIGHT.input, padding=6)
        search.pack(fill="x", pady=(0, 8))
        icon = tk.Canvas(
            search.inner,
            width=SEARCH_ICON_SIZE,
            height=SEARCH_ICON_SIZE,
            background=MIDNIGHT.input,
            highlightthickness=0,
        )
        draw_icon(icon, IconName.SEARCH, SEARCH_ICON_SIZE, MIDNIGHT.muted)
        icon.pack(side="left", padx=(2, 6))
        self.search_entry = tk.Entry(
            search.inner,
            textvariable=self.search_variable,
            font=BODY_FONT,
            background=MIDNIGHT.input,
            foreground=MIDNIGHT.text,
            insertbackground=MIDNIGHT.text,
            relief="flat",
            highlightthickness=0,
        )
        self.search_entry.pack(side="left", fill="x", expand=True)
        self.search_entry.bind(
            "<Escape>", lambda _event: self.search_variable.set("")
        )
        area = ttk.Frame(self)
        area.pack(fill="both", expand=True)
        self._canvas = tk.Canvas(
            area,
            background=MIDNIGHT.background,
            highlightthickness=0,
            width=LIST_WIDTH,
        )
        scrollbar = ttk.Scrollbar(
            area, orient="vertical", command=self._canvas.yview
        )
        self._canvas.configure(yscrollcommand=scrollbar.set)
        self._canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self._rows_frame = tk.Frame(
            self._canvas, background=MIDNIGHT.background
        )
        window = self._canvas.create_window(
            0, 0, window=self._rows_frame, anchor="nw"
        )
        self._rows_frame.bind(
            "<Configure>",
            lambda _event: self._canvas.configure(
                scrollregion=self._canvas.bbox("all")
            ),
        )
        self._canvas.bind(
            "<Configure>",
            lambda event: self._canvas.itemconfigure(
                window, width=event.width
            ),
        )
        self.empty_label = tk.Label(
            self._rows_frame,
            text=NO_MATCH,
            font=BODY_FONT,
            background=MIDNIGHT.background,
            foreground=MIDNIGHT.muted,
        )
        self.hint_label = tk.Label(
            self,
            font=SMALL_FONT,
            background=MIDNIGHT.background,
            foreground=MIDNIGHT.muted,
            anchor="w",
        )
        self.hint_label.pack(fill="x", pady=(6, 0))

    def _make_row(self, entry: BotEntry) -> BotRow:
        """A row with the actions that fit the bot."""
        name = entry.name
        if entry.builtin:
            actions = {
                "copy": (
                    IconName.COPY,
                    f"Copy {name} into a bot of your own",
                    lambda: self.on_copy(name),
                )
            }
        else:
            actions = {
                "delete": (
                    IconName.DELETE,
                    f"Delete {name}",
                    lambda: self.on_delete(name),
                ),
                "rename": (
                    IconName.RENAME,
                    f"Rename {name}",
                    lambda: self.on_rename(name),
                ),
            }
        row = BotRow(self._rows_frame, entry, actions)
        for widget in (row, row.inner, row.name_label, row.tag_label):
            widget.bind("<Button-1>", self._make_open(entry))
        for button in row.buttons.values():
            button.bind("<Enter>", self._make_hint(button.tooltip), add="+")
            button.bind("<Leave>", self._make_hint(""), add="+")
        return row

    def _make_open(
        self, entry: BotEntry
    ) -> Callable[["tk.Event[tk.Misc]"], None]:
        """A click handler that opens ``entry`` (a closure)."""

        def open_bot(_event: "tk.Event[tk.Misc]") -> None:
            self.on_open(entry)

        return open_bot

    def _make_hint(self, text: str) -> Callable[["tk.Event[tk.Misc]"], None]:
        """A hover handler that writes ``text`` in the hint line."""

        def show(_event: "tk.Event[tk.Misc]") -> None:
            self.hint_label.configure(text=text)

        return show

    def _show_rows(self) -> None:
        """Show the rows that match the search, in order."""
        self.shown = matching_bots(self._entries, self.search_variable.get())
        for row in self.rows.values():
            row.pack_forget()
        self.empty_label.pack_forget()
        for entry in self.shown:
            self.rows[entry].pack(fill="x", pady=(0, 4))
        if not self.shown:
            self.empty_label.pack(pady=12)
