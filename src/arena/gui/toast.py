"""The check toast: a small rounded note over the code.

It spins while a bot is being checked, turns green and fades away when
the check passes, and turns red and stays when it fails, with a link to
the line of the problem.
"""

import tkinter as tk
from collections.abc import Callable
from typing import Final, Literal

from arena.gui.icons import IconButton, IconName
from arena.gui.rounded import RoundedPanel
from arena.gui.theme import BODY_FONT, HEADING_FONT, MIDNIGHT, SMALL_FONT

SPIN_MS: Final = 80
SUCCESS_MS: Final = 2500
SPINNER_SIZE: Final = 18
SPIN_STEP: Final = 30
MESSAGE_WIDTH: Final = 320

ToastState = Literal["hidden", "checking", "success", "error"]


class Toast(RoundedPanel):
    """Shows how the last check of a bot went."""

    def __init__(
        self,
        master: tk.Misc,
        on_line: Callable[[int], None],
        over: tk.Misc | None = None,
    ) -> None:
        """Create a hidden toast.

        Args:
            master: The widget the toast is placed over.
            on_line: Called with the line number when the user clicks the
                "line N" link of an error.
            over: The widget the toast sits on (its top-right corner);
                ``master`` if not given.
        """
        self._over = over
        super().__init__(master, fill=MIDNIGHT.surface, padding=12)
        self.on_line = on_line
        self.state: ToastState = "hidden"
        self.spinner_angle = 0
        self._line: int | None = None
        self._spin_timer: str | None = None
        self._hide_timer: str | None = None
        self._build()

    def show_checking(self) -> None:
        """A spinner and "Checking…" until the result is known."""
        self._show("checking", "Checking…", MIDNIGHT.muted, "", None)
        self._spin()

    def show_success(self, message: str) -> None:
        """A green note that hides by itself after a moment."""
        self._show("success", "Check passed", MIDNIGHT.success, message, None)
        self._hide_timer = self.after(SUCCESS_MS, self.hide)

    def show_error(self, message: str, line: int | None) -> None:
        """A red note with the problem; it stays until it is closed."""
        self._show("error", "Check failed", MIDNIGHT.error, message, line)

    def hide(self) -> None:
        """Take the toast away and stop its timers."""
        self._cancel_timers()
        self.state = "hidden"
        self.place_forget()

    def destroy(self) -> None:
        """Stop the timers before the widget goes away."""
        self._cancel_timers()
        super().destroy()

    def _build(self) -> None:
        """Spinner, title and close button on top; message and link below."""
        top = tk.Frame(self.inner, background=MIDNIGHT.surface)
        top.pack(fill="x")
        self.spinner = tk.Canvas(
            top,
            width=SPINNER_SIZE,
            height=SPINNER_SIZE,
            background=MIDNIGHT.surface,
            highlightthickness=0,
        )
        self.spinner.pack(side="left", padx=(0, 8))
        self.title_label = tk.Label(
            top, font=HEADING_FONT, background=MIDNIGHT.surface, anchor="w"
        )
        self.title_label.pack(side="left", fill="x", expand=True)
        self.close_button = IconButton(
            top,
            IconName.CLOSE,
            self.hide,
            "Close",
            background=MIDNIGHT.surface,
        )
        self.close_button.pack(side="right", padx=(12, 0))
        self.message_label = tk.Label(
            self.inner,
            font=BODY_FONT,
            background=MIDNIGHT.surface,
            foreground=MIDNIGHT.text,
            anchor="w",
            justify="left",
            wraplength=MESSAGE_WIDTH,
        )
        self.message_label.pack(fill="x", pady=(6, 0))
        self.line_label = tk.Label(
            self.inner,
            font=SMALL_FONT,
            background=MIDNIGHT.surface,
            foreground=MIDNIGHT.accent_text,
            anchor="w",
            cursor="hand2",
        )
        self.line_label.pack(fill="x")
        self.line_label.bind("<Button-1>", lambda _event: self._go_to_line())

    def _show(
        self,
        state: ToastState,
        title: str,
        colour: str,
        message: str,
        line: int | None,
    ) -> None:
        """Show the toast in one state; the previous state's timers end."""
        self._cancel_timers()
        self.state = state
        self._line = line
        self.title_label.configure(text=title, foreground=colour)
        self.message_label.configure(text=message)
        self.line_label.configure(text="" if line is None else f"line {line}")
        self.spinner.delete("all")
        if state != "checking":
            # A small dot in the state's colour instead of the spinner.
            self.spinner.create_oval(4, 4, 14, 14, fill=colour, outline="")
        self.place(
            in_=self._over or self.master, relx=1.0, x=-16, y=12, anchor="ne"
        )
        # A canvas's own lift() moves drawn items; raise the widget.
        self.tk.call("raise", str(self))

    def _spin(self) -> None:
        """Turn the spinner one step and plan the next one."""
        self._spin_timer = None
        self.spinner.delete("all")
        self.spinner.create_arc(
            2,
            2,
            SPINNER_SIZE - 2,
            SPINNER_SIZE - 2,
            start=self.spinner_angle,
            extent=270,
            style="arc",
            outline=MIDNIGHT.accent,
            width=3,
        )
        self.spinner_angle = (self.spinner_angle + SPIN_STEP) % 360
        self._spin_timer = self.after(SPIN_MS, self._spin)

    def _go_to_line(self) -> None:
        """The "line N" link was clicked."""
        if self._line is not None:
            self.on_line(self._line)

    def _cancel_timers(self) -> None:
        """Stop spinning and forget a planned hide."""
        for timer in (self._spin_timer, self._hide_timer):
            if timer is not None:
                self.after_cancel(timer)
        self._spin_timer = self._hide_timer = None
