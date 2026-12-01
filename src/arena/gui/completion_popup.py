"""A small list of suggestions under the cursor of a text widget.

The editor decides when to show it and with which suggestions; the popup
only shows them, lets the user choose with the keyboard or the mouse and
inserts the rest of the chosen name.
"""

import tkinter as tk
import weakref
from collections.abc import Sequence
from typing import Final

from arena.gui.completion import Completion
from arena.gui.theme import MIDNIGHT

VISIBLE_ROWS: Final = 8
BACKGROUND: Final = MIDNIGHT.surface
DETAIL_COLOUR: Final = MIDNIGHT.muted
SELECTED_BACKGROUND: Final = MIDNIGHT.accent_background

# Left, middle and right: the only buttons that are a click elsewhere.
CLICK_BUTTONS: Final = frozenset({1, 2, 3})


class CompletionPopup:
    """Suggestions for the word being typed in ``text_widget``."""

    def __init__(self, text_widget: tk.Text) -> None:
        """Prepare the popup for ``text_widget``; it starts closed."""
        self.text_widget = text_widget
        self.is_open = False
        self._items: list[Completion] = []
        self._typed_length = 0
        # The chosen row; kept here because Listbox.curselection is
        # untyped and a click needs to update it anyway.
        self._index = 0
        self.window = tk.Toplevel(text_widget)
        self.window.withdraw()
        self.window.overrideredirect(True)
        self.window.transient(text_widget.winfo_toplevel())
        self.listbox = tk.Listbox(
            self.window,
            height=VISIBLE_ROWS,
            width=32,
            activestyle="none",
            exportselection=False,
            font=text_widget.cget("font"),
            background=BACKGROUND,
            foreground=MIDNIGHT.text,
            selectbackground=SELECTED_BACKGROUND,
            selectforeground=MIDNIGHT.text,
            borderwidth=1,
            relief="solid",
        )
        self.listbox.pack(fill="both", expand=True)
        self.detail_label = tk.Label(
            self.window,
            anchor="w",
            background=BACKGROUND,
            foreground=DETAIL_COLOUR,
            borderwidth=1,
            relief="solid",
            padx=4,
        )
        self.detail_label.pack(fill="x")
        # A click anywhere else in the main window closes the list; the
        # list is a window of its own, so its clicks do not count.
        # The binding outlives the editor, so it holds the popup only
        # weakly: a removed editor can still be freed.
        popup = weakref.ref(self)

        def on_click_elsewhere(event: "tk.Event[tk.Misc]") -> None:
            alive = popup()
            # The wheel and extra buttons are no click elsewhere: Tk 8.6
            # on X11 sends the wheel as buttons 4 and 5, and Tk 9 numbers
            # extra mouse buttons from 8.
            if event.num not in CLICK_BUTTONS:
                return
            if alive is not None and alive.is_open:
                alive.close()

        text_widget.winfo_toplevel().bind(
            "<ButtonPress>", on_click_elsewhere, add="+"
        )
        self.listbox.bind("<ButtonRelease-1>", self._on_click)
        self.listbox.bind("<Double-Button-1>", lambda _event: self.accept())

    def show(self, items: Sequence[Completion], typed_length: int) -> None:
        """Show ``items`` for a word of which ``typed_length`` is typed."""
        if not items:
            self.close()
            return
        self._items = list(items)
        self._typed_length = typed_length
        self.listbox.delete(0, "end")
        for item in self._items:
            self.listbox.insert("end", item.text)
        self.listbox.configure(height=min(VISIBLE_ROWS, len(self._items)))
        self._select(0)
        self._place()
        self.window.deiconify()
        self.window.lift()
        self.is_open = True

    def close(self) -> None:
        """Hide the popup."""
        self.window.withdraw()
        self.is_open = False

    def selected(self) -> str | None:
        """The chosen name, if the popup is open."""
        if not self.is_open or not self._items:
            return None
        return self._items[self._index].text

    def move(self, step: int) -> None:
        """Choose the suggestion ``step`` rows below (or above) this one."""
        last = len(self._items) - 1
        self._select(max(0, min(last, self._index + step)))

    def accept(self, typed_length: int | None = None) -> None:
        """Replace the typed part of the word with the chosen name.

        Args:
            typed_length: How many characters in front of the cursor
                belong to the word now; by default as many as when the
                popup was opened.
        """
        name = self.selected()
        typed = self._typed_length if typed_length is None else typed_length
        if name is not None:
            start = f"insert - {typed}c"
            self.text_widget.delete(start, "insert")
            self.text_widget.insert("insert", name)
        self.close()
        self.text_widget.focus_set()

    def _select(self, index: int) -> None:
        """Mark one row as chosen and show its detail."""
        self._index = index
        self.listbox.selection_clear(0, "end")
        self.listbox.selection_set(index)
        self.listbox.see(index)
        detail = self._items[index].detail if self._items else ""
        self.detail_label.configure(text=detail)

    def _on_click(self, event: "tk.Event[tk.Listbox]") -> None:
        """Choose the row under the mouse (a double click inserts it)."""
        if self._items:
            # Typeshed leaves Listbox.nearest unannotated; it returns a row.
            listbox = self.listbox
            row = listbox.nearest(event.y)  # type: ignore[no-untyped-call]
            self._select(int(row))

    def _place(self) -> None:
        """Put the popup just under the cursor."""
        box = self.text_widget.bbox("insert")
        x, y, height = (box[0], box[1], box[3]) if box else (0, 0, 0)
        self.window.geometry(
            f"+{self.text_widget.winfo_rootx() + x}"
            f"+{self.text_widget.winfo_rooty() + y + height}"
        )
