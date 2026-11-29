"""A small note that appears next to a widget while the mouse rests on it.

It replaces hint lines elsewhere in the window: the explanation shows
right where the user is looking, and nothing else moves.
"""

import tkinter as tk
from typing import Final

from arena.gui.theme import MIDNIGHT, SMALL_FONT

TOOLTIP_DELAY_MS: Final = 450
TOOLTIP_GAP: Final = 6


def tooltip_left(left: int, width: int, screen_width: int) -> int:
    """Where a tooltip starts so that it does not leave the screen.

    >>> tooltip_left(1900, 120, 1920), tooltip_left(10, 120, 1920)
    (1788, 10)
    """
    return max(0, min(left, screen_width - width - 2 * TOOLTIP_GAP))


class Tooltip:
    """Shows ``text`` under ``widget`` after the mouse rests on it."""

    def __init__(
        self, widget: tk.Misc, text: str, automatic: bool = True
    ) -> None:
        """Attach a tooltip to ``widget``.

        Args:
            widget: The widget to explain.
            text: The explanation.
            automatic: Show it whenever the mouse rests on the widget;
                otherwise only when :meth:`show_for` asks (near the
                mouse), as for one cell of a table.
        """
        self.widget = widget
        self.text = text
        self.automatic = automatic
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
        if automatic:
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

    def show_for(self, text: str) -> None:
        """Show ``text`` near the mouse soon (unless it already shows)."""
        if text == self.text and (self.shown or self._timer is not None):
            return
        self.text = text
        self.label.configure(text=text)
        self._plan()

    def _plan(self) -> None:
        """Show the note after a short rest of the mouse."""
        self.hide()
        self._timer = self.widget.after(TOOLTIP_DELAY_MS, self._show)

    def _show(self) -> None:
        """Show the note just under the widget."""
        self._timer = None
        if not self.widget.winfo_exists():
            return
        if self.automatic:
            left = self.widget.winfo_rootx()
            top = (
                self.widget.winfo_rooty()
                + self.widget.winfo_height()
                + TOOLTIP_GAP
            )
        else:
            left = self.widget.winfo_pointerx() + 2 * TOOLTIP_GAP
            top = self.widget.winfo_pointery() + 3 * TOOLTIP_GAP
        self.window.update_idletasks()
        left = tooltip_left(
            left, self.window.winfo_reqwidth(), self.window.winfo_screenwidth()
        )
        self.window.geometry(f"+{left}+{top}")
        self.window.deiconify()
        self.window.lift()
        self.shown = True
