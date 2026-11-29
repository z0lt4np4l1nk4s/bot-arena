"""A date field that opens a small dark calendar.

The standard library has no date picker, so this one is drawn from
labels: a month title with arrows, the weekday names and the days. A
click on a day picks it; Clear empties the field.
"""

import calendar
import tkinter as tk
import weakref
from collections.abc import Callable
from datetime import date
from tkinter import ttk
from typing import Final

from arena.gui.rounded import RoundedButton
from arena.gui.theme import BODY_FONT, HEADING_FONT, MIDNIGHT, SMALL_FONT
from arena.gui.tooltip import tooltip_left

WEEKDAYS: Final = ("Mo", "Tu", "We", "Th", "Fr", "Sa", "Su")
DATE_FORMAT: Final = "%d.%m.%Y"
# Darker than the tables it opens over, so the two do not melt together.
CALENDAR_BACKGROUND: Final = MIDNIGHT.background


def month_grid(year: int, month: int) -> list[list[int]]:
    """The weeks of a month, Monday first; 0 marks a day of another month.

    >>> month_grid(2026, 2)[0]
    [0, 0, 0, 0, 0, 0, 1]
    """
    return calendar.Calendar(firstweekday=0).monthdayscalendar(year, month)


def shift_month(year: int, month: int, step: int) -> tuple[int, int]:
    """The month ``step`` months away from ``year``-``month``.

    >>> shift_month(2026, 12, 1), shift_month(2026, 1, -1)
    ((2027, 1), (2025, 12))
    """
    index = year * 12 + (month - 1) + step
    return index // 12, index % 12 + 1


class CalendarPopup(tk.Toplevel):
    """One month to pick a day from, under the field that opened it."""

    def __init__(
        self,
        master: tk.Misc,
        selected: date | None,
        today: date,
        on_pick: Callable[[date | None], None],
    ) -> None:
        """Open the calendar on the selected day's month, or today's.

        Args:
            master: The field that opened the calendar.
            selected: The chosen day (filled), or ``None``.
            today: Today, marked with the accent colour.
            on_pick: Called with the picked day, or ``None`` for Clear.
        """
        super().__init__(
            master,
            background=CALENDAR_BACKGROUND,
            highlightthickness=1,
            highlightbackground=MIDNIGHT.border,
            highlightcolor=MIDNIGHT.border,
        )
        self.overrideredirect(True)
        self.on_pick = on_pick
        self.today = today
        self.selected = selected
        shown = selected or today
        self.year, self.month = shown.year, shown.month
        self.day_labels: dict[int, tk.Label] = {}
        self._build()
        self._show_month()
        self.bind("<Escape>", lambda _event: self.destroy())

    def pick(self, day: int) -> None:
        """Pick ``day`` of the shown month and close."""
        picked = date(self.year, self.month, day)
        self.destroy()
        self.on_pick(picked)

    def clear(self) -> None:
        """Empty the field and close."""
        self.destroy()
        self.on_pick(None)

    def move(self, step: int) -> None:
        """Show the month ``step`` months away."""
        self.year, self.month = shift_month(self.year, self.month, step)
        self._show_month()

    def _build(self) -> None:
        """The month title with arrows, then the grid, then Clear."""
        top = tk.Frame(self, background=CALENDAR_BACKGROUND)
        top.pack(fill="x", padx=10, pady=(10, 4))
        self.previous_button = RoundedButton(
            top, "<", lambda: self.move(-1), background=CALENDAR_BACKGROUND
        )
        self.previous_button.pack(side="left")
        self.next_button = RoundedButton(
            top, ">", lambda: self.move(1), background=CALENDAR_BACKGROUND
        )
        self.next_button.pack(side="right")
        self.title_label = tk.Label(
            top,
            font=HEADING_FONT,
            background=CALENDAR_BACKGROUND,
            foreground=MIDNIGHT.text,
        )
        self.title_label.pack(side="left", expand=True)
        self.grid_frame = tk.Frame(self, background=CALENDAR_BACKGROUND)
        self.grid_frame.pack(padx=10)
        bottom = tk.Frame(self, background=CALENDAR_BACKGROUND)
        bottom.pack(fill="x", padx=10, pady=(4, 10))
        self.clear_button = RoundedButton(
            bottom,
            "Clear",
            self.clear,
            "ghost",
            background=CALENDAR_BACKGROUND,
        )
        self.clear_button.pack(side="right")

    def _show_month(self) -> None:
        """Fill the grid with the weekday names and the shown month."""
        for child in self.grid_frame.winfo_children():
            child.destroy()
        self.day_labels = {}
        self.title_label.configure(
            text=f"{calendar.month_name[self.month]} {self.year}"
        )
        for column, name in enumerate(WEEKDAYS):
            tk.Label(
                self.grid_frame,
                text=name,
                font=SMALL_FONT,
                width=3,
                background=CALENDAR_BACKGROUND,
                foreground=MIDNIGHT.muted,
            ).grid(row=0, column=column, padx=1, pady=1)
        weeks = month_grid(self.year, self.month)
        for row, week in enumerate(weeks, start=1):
            for column, day in enumerate(week):
                if day:
                    self._day_label(day).grid(
                        row=row, column=column, padx=1, pady=1
                    )

    def _day_label(self, day: int) -> tk.Label:
        """One day: the selected one filled, today in the accent colour."""
        this = date(self.year, self.month, day)
        chosen = this == self.selected
        label = tk.Label(
            self.grid_frame,
            text=str(day),
            font=BODY_FONT,
            width=3,
            cursor="hand2",
            background=MIDNIGHT.accent if chosen else CALENDAR_BACKGROUND,
            foreground=(
                MIDNIGHT.background
                if chosen
                else MIDNIGHT.accent_text
                if this == self.today
                else MIDNIGHT.text
            ),
        )
        label.bind("<Button-1>", lambda _event: self.pick(day))
        if not chosen:
            label.bind(
                "<Enter>",
                lambda _event: label.configure(background=MIDNIGHT.hover),
            )
            label.bind(
                "<Leave>",
                lambda _event: label.configure(background=CALENDAR_BACKGROUND),
            )
        self.day_labels[day] = label
        return label


class DateField(ttk.Frame):
    """A button that shows a date (or a placeholder) and opens a calendar."""

    def __init__(
        self,
        master: tk.Misc,
        placeholder: str,
        on_change: Callable[[], None],
        clock: Callable[[], date] = date.today,
    ) -> None:
        """Create an empty field.

        Args:
            master: The parent widget.
            placeholder: The text while no date is chosen, e.g. "All dates".
            on_change: Called after the date changed.
            clock: Gives today's date when the calendar opens (the
                default is the real one; tests pass a fixed day).
        """
        super().__init__(master)
        self.placeholder = placeholder
        self.on_change = on_change
        self.clock = clock
        self._value: date | None = None
        self._popup: CalendarPopup | None = None
        # One width whether it shows the placeholder or a date.
        self.button = RoundedButton(
            self, placeholder, self._on_button, "ghost"
        )
        self.button.fit([date(2000, 12, 28).strftime(DATE_FORMAT)])
        self.button.pack()
        # A click anywhere else in the main window closes the calendar.
        # The binding outlives the field, so it holds it only weakly.
        field = weakref.ref(self)

        def on_click_elsewhere(_event: object) -> None:
            alive = field()
            if alive is not None:
                alive.close_calendar()

        self.winfo_toplevel().bind(
            "<ButtonPress>", on_click_elsewhere, add="+"
        )

    @property
    def value(self) -> date | None:
        """The chosen date, or ``None`` for no limit."""
        return self._value

    def set_value(self, value: date | None) -> None:
        """Choose a date (``None`` empties the field) and tell the owner."""
        self._value = value
        if value is None:
            self.button.set_text(self.placeholder)
        else:
            self.button.set_text(value.strftime(DATE_FORMAT))
        self.on_change()

    def _on_button(self) -> None:
        """The field was clicked."""
        self.open_calendar()

    def close_calendar(self) -> None:
        """Close the calendar if it is open."""
        if self._popup is not None and self._popup.winfo_exists():
            self._popup.destroy()
        self._popup = None

    def open_calendar(self) -> CalendarPopup:
        """Show the calendar under the field (only one at a time)."""
        self.close_calendar()
        popup = CalendarPopup(self, self._value, self.clock(), self.set_value)
        self._popup = popup
        popup.update_idletasks()
        left = tooltip_left(
            self.winfo_rootx(),
            popup.winfo_reqwidth(),
            popup.winfo_screenwidth(),
        )
        popup.geometry(
            f"+{left}+{self.winfo_rooty() + self.winfo_height() + 4}"
        )
        popup.focus_set()
        return popup
