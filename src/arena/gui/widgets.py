"""Small widgets that ttk cannot draw well: switch, card and side menu.

They are drawn with tk frames, labels and rounded canvas shapes coloured
from the theme, so they look the same on every system and need no
images.
"""

import tkinter as tk
from collections.abc import Callable, Sequence
from tkinter import ttk
from typing import Final, Literal

from arena.gui.icons import IconName, draw_icon
from arena.gui.rounded import SHAPE, RoundedPanel
from arena.gui.theme import (
    BODY_FONT,
    HEADING_FONT,
    MENU_FONT,
    MIDNIGHT,
    SMALL_FONT,
)

STRIPE_WIDTH: Final = 3
CARD_PADDING: Final = 10
MENU_WIDTH: Final = 200
MENU_ICON_SIZE: Final = 22

StripeSide = Literal["top", "left", "right"]

# Sent to a page when another page takes its place, so it can close
# its floating windows (suggestions, calendar).
PAGE_HIDDEN: Final = "<<PageHidden>>"


def is_digits(text: str, longest: int) -> bool:
    """Whether ``text`` may stand in a number field: digits only.

    >>> is_digits("42", 19), is_digits("", 19), is_digits("4.2", 19)
    (True, True, False)
    """
    if len(text) > longest:
        return False
    return text == "" or (text.isascii() and text.isdigit())


def accept_only_digits(entry: ttk.Entry, longest: int) -> None:
    """Let ``entry`` take only digits, at most ``longest`` of them.

    Typing or pasting anything else is refused at once.
    """
    command = entry.register(lambda proposed: is_digits(proposed, longest))
    entry.configure(validate="key", validatecommand=(command, "%P"))


class AutoScrollbar(ttk.Scrollbar):
    """A scrollbar that is only there when there is something to scroll.

    It works with ``grid`` and ``pack``: it takes itself out when the
    whole content fits and puts itself back, in the same place, when it
    does not.
    """

    def __init__(
        self,
        master: tk.Misc,
        orient: Literal["horizontal", "vertical"] = "vertical",
        command: Callable[..., tuple[float, float] | None] | str = "",
    ) -> None:
        """Create the scrollbar; place it with grid or pack as usual."""
        super().__init__(master, orient=orient, command=command)
        self._manager = ""
        self._pack_options: dict[str, object] = {}

    def set(self, first: float | str, last: float | str) -> None:
        """Move the slider, and hide or show the scrollbar as needed."""
        fits = float(first) <= 0.0 and float(last) >= 1.0
        manager = self.winfo_manager()
        if fits and manager:
            self._hide(manager)
        elif not fits and not manager and self._manager:
            self._show()
        super().set(first, last)

    def _hide(self, manager: str) -> None:
        """Take the scrollbar out of its layout, remembering where."""
        self._manager = manager
        if manager == "pack":
            options = dict(self.pack_info())
            options["in_"] = options.pop("in")
            self._pack_options = options
            self.pack_forget()
        else:
            self.grid_remove()

    def _show(self) -> None:
        """Put the scrollbar back where it was."""
        if self._manager != "pack":
            self.grid()
            return
        container = self._pack_options["in_"]
        siblings = [
            widget
            for widget in getattr(container, "pack_slaves", list)()
            if widget is not self
        ]
        # Packed before the others again, so it gets its room first.
        options = dict(self._pack_options)
        if siblings:
            options["before"] = siblings[0]
        # The options were read back from pack_info as plain values; the
        # stubs want each keyword typed separately, which a dict cannot be.
        self.pack(**options)  # type: ignore[arg-type]


class SegmentedSwitch(RoundedPanel):
    """Options side by side, exactly one of them selected.

    A rounded track holds one rounded segment per option; the selected
    one is filled with the accent colour.
    """

    def __init__(
        self,
        master: tk.Misc,
        options: Sequence[str],
        on_change: Callable[[str], None],
        selected: str | None = None,
    ) -> None:
        """Create the switch.

        Args:
            master: The parent widget.
            options: The texts of the options, in order.
            on_change: Called with the option the user changed to.
            selected: The option selected at the start; the first one if
                not given.
        """
        super().__init__(master, fill=MIDNIGHT.surface, padding=3)
        self.on_change = on_change
        self.labels: dict[str, tk.Label] = {}
        self.segments: dict[str, RoundedPanel] = {}
        for option in options:
            segment = RoundedPanel(
                self.inner,
                fill=MIDNIGHT.surface,
                background=MIDNIGHT.surface,
                padding=3,
                radius=6,
            )
            segment.pack(side="left")
            label = tk.Label(
                segment.inner,
                text=option,
                font=BODY_FONT,
                padx=12,
                pady=2,
                cursor="hand2",
            )
            label.pack()
            for widget in (segment, segment.inner, label):
                widget.bind("<Button-1>", self._make_click(option))
            self.labels[option] = label
            self.segments[option] = segment
        self._selected = selected if selected is not None else options[0]
        self._paint()

    @property
    def selected(self) -> str:
        """The selected option."""
        return self._selected

    def select(self, option: str) -> None:
        """Select ``option``; tell the owner only if the choice changed.

        Raises:
            ValueError: If ``option`` is not one of the options.
        """
        if option not in self.labels:
            raise ValueError(f"unknown option: {option}")
        if option == self._selected:
            return
        self._selected = option
        self._paint()
        self.on_change(option)

    def _make_click(
        self, option: str
    ) -> Callable[["tk.Event[tk.Misc]"], None]:
        """A click handler that selects ``option`` (a closure)."""

        def click(_event: "tk.Event[tk.Misc]") -> None:
            self.select(option)

        return click

    def _paint(self) -> None:
        """The selected option in the accent colour, the others muted."""
        for option, label in self.labels.items():
            chosen = option == self._selected
            fill = MIDNIGHT.accent if chosen else MIDNIGHT.surface
            self.segments[option].set_fill(fill)
            label.configure(
                background=fill,
                foreground=MIDNIGHT.background if chosen else MIDNIGHT.muted,
            )


class Card(RoundedPanel):
    """A rounded surface panel with a small title and an optional stripe."""

    def __init__(
        self,
        master: tk.Misc,
        title: str = "",
        stripe: str | None = None,
        stripe_side: StripeSide = "top",
    ) -> None:
        """Create the card; put its content into :attr:`body`.

        Args:
            master: The parent widget.
            title: A short title, shown in small upper-case letters.
            stripe: The colour of the stripe along one edge, if any.
            stripe_side: The edge with the stripe.
        """
        # Set before the panel draws itself for the first time.
        self.stripe_colour = stripe
        self._stripe_side = stripe_side
        super().__init__(master, fill=MIDNIGHT.surface, padding=CARD_PADDING)
        self.title_label = tk.Label(
            self.inner,
            text=title.upper(),
            font=SMALL_FONT,
            background=MIDNIGHT.surface,
            foreground=MIDNIGHT.muted,
            anchor="w",
        )
        if title:
            self.title_label.pack(fill="x", pady=(0, 4))
        self.body = tk.Frame(self.inner, background=MIDNIGHT.surface)
        self.body.pack(fill="both", expand=True)

    def _draw(self) -> None:
        """The card's shape, with the stripe showing along one edge."""
        if self.stripe_colour is None:
            super()._draw()
            return
        self.delete(SHAPE)
        width, height = self._size()
        inset = {
            "top": (0, STRIPE_WIDTH, width, height),
            "left": (STRIPE_WIDTH, 0, width, height),
            "right": (0, 0, width - STRIPE_WIDTH, height),
        }[self._stripe_side]
        # The card's own shape, moved off one edge, lies over a full shape
        # in the stripe colour (shapes keep their drawing order), so a
        # rounded stripe shows on that edge only.
        self._shape((0, 0, width, height), self.stripe_colour)
        self._shape(inset, self.fill)


class SideMenu(tk.Frame):
    """The menu on the left: the application's name and one item per page."""

    def __init__(
        self, master: tk.Misc, on_select: Callable[[str], None]
    ) -> None:
        """Create an empty menu.

        Args:
            master: The parent widget.
            on_select: Called with an item's key when the user picks it.
        """
        super().__init__(master, background=MIDNIGHT.sidebar, width=MENU_WIDTH)
        self.on_select = on_select
        self.items: dict[str, RoundedPanel] = {}
        self._titles: list[str] = []
        self._parts: dict[str, tuple[tk.Canvas, tk.Label]] = {}
        self._icons: dict[str, IconName] = {}
        self._selected: str | None = None
        self.pack_propagate(False)
        tk.Label(
            self,
            text="Bot Arena",
            font=HEADING_FONT,
            background=MIDNIGHT.sidebar,
            foreground=MIDNIGHT.accent_text,
            anchor="w",
        ).pack(fill="x", padx=16, pady=(18, 16))
        # A thin line between the menu and the page.
        tk.Frame(self, background=MIDNIGHT.sidebar_border, width=1).place(
            relx=1.0, x=-1, y=0, relheight=1.0
        )

    @property
    def titles(self) -> list[str]:
        """The titles of the items, in order."""
        return list(self._titles)

    @property
    def selected(self) -> str | None:
        """The key of the selected item, if any."""
        return self._selected

    def add_item(self, key: str, title: str, icon: IconName) -> None:
        """Add an item at the bottom of the menu."""
        item = RoundedPanel(
            self,
            fill=MIDNIGHT.sidebar,
            background=MIDNIGHT.sidebar,
            padding=4,
        )
        item.configure(cursor="hand2")
        item.pack(fill="x", padx=8, pady=2)
        canvas = tk.Canvas(
            item.inner,
            width=MENU_ICON_SIZE,
            height=MENU_ICON_SIZE,
            highlightthickness=0,
        )
        canvas.pack(side="left", padx=(10, 12), pady=9)
        label = tk.Label(item.inner, text=title, font=MENU_FONT, anchor="w")
        label.pack(side="left", fill="x", expand=True)
        for widget in (item, item.inner, canvas, label):
            widget.bind("<Button-1>", self._make_click(key))
            widget.bind("<Enter>", self._make_hover(key, True))
            widget.bind("<Leave>", self._make_hover(key, False))
        self.items[key] = item
        self._parts[key] = (canvas, label)
        self._icons[key] = icon
        self._titles.append(title)
        self._paint(key, hovered=False)

    def select(self, key: str) -> None:
        """Highlight the item ``key`` without telling the owner.

        Raises:
            KeyError: If there is no such item.
        """
        if key not in self.items:
            raise KeyError(key)
        previous, self._selected = self._selected, key
        if previous is not None:
            self._paint(previous, hovered=False)
        self._paint(key, hovered=False)

    def invoke(self, key: str) -> None:
        """Select the item ``key`` and tell the owner, as a click does."""
        self.select(key)
        self.on_select(key)

    def _make_click(self, key: str) -> Callable[["tk.Event[tk.Misc]"], None]:
        """A click handler for the item ``key`` (a closure)."""

        def click(_event: "tk.Event[tk.Misc]") -> None:
            self.invoke(key)

        return click

    def _make_hover(
        self, key: str, hovered: bool
    ) -> Callable[["tk.Event[tk.Misc]"], None]:
        """A handler that lightens or restores the item ``key``."""

        def hover(_event: "tk.Event[tk.Misc]") -> None:
            self._paint(key, hovered)

        return hover

    def _paint(self, key: str, hovered: bool) -> None:
        """Colour one item: selected, under the mouse or plain."""
        if key == self._selected:
            background, foreground = (
                MIDNIGHT.accent_background,
                MIDNIGHT.accent_text,
            )
        elif hovered:
            background, foreground = MIDNIGHT.hover, MIDNIGHT.text
        else:
            background, foreground = MIDNIGHT.sidebar, MIDNIGHT.muted
        canvas, label = self._parts[key]
        self.items[key].set_fill(background)
        label.configure(background=background, foreground=foreground)
        canvas.configure(background=background)
        canvas.delete("icon")
        draw_icon(canvas, self._icons[key], MENU_ICON_SIZE, foreground)


def add_placeholder(
    entry: tk.Entry, variable: tk.StringVar, text: str
) -> tk.Label:
    """Show ``text`` in grey inside ``entry`` while it is empty.

    Args:
        entry: The field; ``variable`` must be its ``textvariable``.
        variable: Holds what was typed.
        text: The hint, e.g. "Search bots".

    Returns:
        The label that shows the hint.
    """
    label = tk.Label(
        entry.master,
        text=text,
        font=entry.cget("font"),
        background=entry.cget("background"),
        foreground=MIDNIGHT.muted,
        cursor="xterm",
    )
    label.bind("<Button-1>", lambda _event: entry.focus_set())

    def show() -> None:
        if variable.get():
            label.place_forget()
        else:
            label.place(in_=entry, x=0, rely=0.5, anchor="w")

    variable.trace_add("write", lambda *_: show())
    show()
    return label
