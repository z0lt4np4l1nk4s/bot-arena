"""Clickable symbols at the end of table rows, like ▶ and ✕.

A Treeview cannot hold buttons, so the actions are plain text columns.
This helper makes them feel like buttons: the row under the mouse
lights up, the cursor becomes a hand over an action, a tooltip says
what it does, and a click runs it for that row.
"""

import tkinter as tk
from collections.abc import Callable, Mapping
from tkinter import ttk

from arena.gui.theme import MIDNIGHT
from arena.gui.tooltip import Tooltip

# Per action column: its tooltip and what it does with a row.
Actions = Mapping[str, tuple[str, Callable[[str], None]]]


class RowActions:
    """Hover, tooltips and clicks for the action columns of a table."""

    def __init__(self, table: ttk.Treeview, actions: Actions) -> None:
        """Attach to ``table``.

        Args:
            table: The table whose last columns are actions.
            actions: For each action column, its tooltip and the function
                called with the clicked row.
        """
        self.table = table
        self.actions = actions
        self.tip = Tooltip(table, "", automatic=False)
        table.tag_configure("hover", background=MIDNIGHT.hover)
        table.bind("<Motion>", self._on_motion, add="+")
        table.bind("<Leave>", lambda _event: self.hover("", ""), add="+")
        table.bind("<ButtonRelease-1>", self._on_click, add="+")

    def hover(self, item: str, column: str) -> None:
        """Light up ``item``; over an action, a hand and its tooltip."""
        table = self.table
        for row in table.tag_has("hover"):
            tags = [tag for tag in table.item(row, "tags") if tag != "hover"]
            table.item(row, tags=tags)
        if item:
            table.item(item, tags=[*table.item(item, "tags"), "hover"])
        action = self.actions.get(column) if item else None
        table.configure(cursor="hand2" if action else "")
        if action is None:
            self.tip.hide()
        else:
            self.tip.show_for(action[0])

    def act(self, item: str, column: str) -> None:
        """Run the action of ``column`` for the row ``item``, if any."""
        action = self.actions.get(column)
        if action is not None and item:
            action[1](item)

    def _column_at(self, x: int) -> str:
        """The name of the column under ``x``."""
        number = self.table.identify_column(x)
        columns = list(self.table["columns"])
        index = int(number[1:]) - 1 if number.startswith("#") else -1
        return columns[index] if 0 <= index < len(columns) else ""

    def _on_motion(self, event: "tk.Event[ttk.Treeview]") -> None:
        """The mouse moved over the table."""
        item = self.table.identify_row(event.y)
        self.hover(item, self._column_at(event.x) if item else "")

    def _on_click(self, event: "tk.Event[ttk.Treeview]") -> None:
        """A click on an action runs it for that row."""
        item = self.table.identify_row(event.y)
        self.act(item, self._column_at(event.x))
