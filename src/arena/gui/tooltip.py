"""A small note that appears next to a widget while the mouse rests on it.

It replaces hint lines elsewhere in the window: the explanation shows
right where the user is looking, and nothing else moves.
"""

import tkinter as tk
from typing import Final

from arena.gui.theme import MIDNIGHT, SMALL_FONT

TOOLTIP_DELAY_MS: Final = 450
TOOLTIP_GAP: Final = 6


class Tooltip:
    """Shows ``text`` under ``widget`` after the mouse rests on it."""

    def __init__(self, widget: tk.Misc, text: str) -> None:
        """Attach a tooltip to ``widget``.

        Args:
            widget: The widget to explain.
            text: The explanation.
        """
        self.widget = widget
        self.text = text
        self.shown = False
        self._timer: str | None = None
        self.window = tk.Toplevel(widget)
        self.window.withdraw()
        self.window.overrideredirect(True)
        self.label = tk.Label(
            self.window,
            text=text,
            font=SMALL_FONT,
            background=MIDNIGHT.surface,
            foreground=MIDNIGHT.text,
            borderwidth=1,
            relief="solid",
            padx=8,
            pady=4,
        )
        self.label.pack()
        widget.bind("<Enter>", lambda _event: self._plan(), add="+")
        widget.bind("<Leave>", lambda _event: self.hide(), add="+")
        widget.bind("<ButtonPress>", lambda _event: self.hide(), add="+")

    def hide(self) -> None:
        """Take the note away (and forget a planned one)."""
        if self._timer is not None:
            self.widget.after_cancel(self._timer)
            self._timer = None
        self.shown = False
        if self.window.winfo_exists():
            self.window.withdraw()

    def _plan(self) -> None:
        """Show the note after a short rest of the mouse."""
        self.hide()
        self._timer = self.widget.after(TOOLTIP_DELAY_MS, self._show)

    def _show(self) -> None:
        """Show the note just under the widget."""
        self._timer = None
        if not self.widget.winfo_exists():
            return
        left = self.widget.winfo_rootx()
        top = (
            self.widget.winfo_rooty()
            + self.widget.winfo_height()
            + TOOLTIP_GAP
        )
        self.window.geometry(f"+{left}+{top}")
        self.window.deiconify()
        self.window.lift()
        self.shown = True
