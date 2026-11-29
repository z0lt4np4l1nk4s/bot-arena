"""Rounded shapes drawn on a canvas: a panel and a button.

Tk widgets are rectangles. These two draw a rounded rectangle (a
smoothed polygon) on a canvas, so cards, menu items and buttons get
rounded corners without any images.
"""

import tkinter as tk
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from tkinter import font
from typing import Final, Literal

from arena.gui.theme import BODY_FONT, MIDNIGHT, button_height

RADIUS: Final = 12
SHAPE: Final = "shape"

ButtonKind = Literal["accent", "ghost", "plain"]


def rounded_rectangle_points(
    left: float, top: float, right: float, bottom: float, radius: float
) -> list[float]:
    """Points of a rounded rectangle, for a smoothed polygon.

    The ends of each straight edge are given twice, so the smoothing
    keeps the edges straight; each corner is given once, so the curve
    only bends towards it and the corner is cut off round. The radius is
    at most half the shorter side.

    >>> rounded_rectangle_points(0, 0, 10, 10, 2)[:10]
    [2, 0, 2, 0, 8, 0, 8, 0, 10, 0]
    """
    radius = min(radius, (right - left) / 2, (bottom - top) / 2)
    edges = [
        ((left + radius, top), (right - radius, top), (right, top)),
        ((right, top + radius), (right, bottom - radius), (right, bottom)),
        ((right - radius, bottom), (left + radius, bottom), (left, bottom)),
        ((left, bottom - radius), (left, top + radius), (left, top)),
    ]
    points: list[float] = []
    for start, end, corner in edges:
        points.extend((*start, *start, *end, *end, *corner))
    return points


class RoundedPanel(tk.Canvas):
    """A rounded area that holds widgets in :attr:`inner`.

    The inner frame is packed into the canvas, so the panel is as large
    as its content plus the padding, and it stretches like a frame.
    """

    def __init__(
        self,
        master: tk.Misc,
        fill: str,
        background: str | None = None,
        padding: int = 10,
        radius: int = RADIUS,
    ) -> None:
        """Create an empty panel.

        Args:
            master: The parent widget.
            fill: The colour of the panel.
            background: The colour around its rounded corners; the page
                colour if not given.
            padding: Space between the edge and the content.
            radius: The radius of the corners.
        """
        super().__init__(
            master,
            background=background or MIDNIGHT.background,
            highlightthickness=0,
            borderwidth=0,
            width=2 * padding,
            height=2 * padding,
        )
        self._fill = fill
        self._radius = radius
        self.inner = tk.Frame(self, background=fill)
        self.inner.pack(fill="both", expand=True, padx=padding, pady=padding)
        self.bind("<Configure>", lambda _event: self._draw(), add="+")
        self._draw()

    @property
    def fill(self) -> str:
        """The colour of the panel."""
        return self._fill

    def set_fill(self, colour: str) -> None:
        """Change the panel's colour (also behind its content)."""
        self._fill = colour
        self.inner.configure(background=colour)
        self.itemconfigure(SHAPE, fill=colour)

    def _size(self) -> tuple[int, int]:
        """The panel's width and height, also before it is shown."""
        width = max(self.winfo_width(), self.winfo_reqwidth())
        height = max(self.winfo_height(), self.winfo_reqheight())
        return width, height

    def _shape(
        self, box: tuple[float, float, float, float], fill: str
    ) -> None:
        """Draw one rounded shape in ``box`` under the content."""
        self.create_polygon(
            rounded_rectangle_points(*box, self._radius),
            smooth=True,
            fill=fill,
            outline="",
            tags=SHAPE,
        )
        self.tag_lower(SHAPE)

    def _draw(self) -> None:
        """Draw the rounded shape at the panel's current size."""
        self.delete(SHAPE)
        width, height = self._size()
        self._shape((0, 0, width, height), self._fill)


@dataclass(frozen=True)
class ButtonColours:
    """The colours of one kind of button."""

    fill: str
    hover: str
    pressed: str
    text: str
    outline: str
    disabled_fill: str
    disabled_text: str


BUTTON_COLOURS: Final = {
    "accent": ButtonColours(
        MIDNIGHT.accent,
        MIDNIGHT.accent_text,
        MIDNIGHT.accent_background,
        MIDNIGHT.background,
        "",
        MIDNIGHT.border,
        MIDNIGHT.muted,
    ),
    "ghost": ButtonColours(
        MIDNIGHT.background,
        MIDNIGHT.surface,
        MIDNIGHT.accent_background,
        MIDNIGHT.muted,
        MIDNIGHT.border,
        MIDNIGHT.background,
        MIDNIGHT.disabled,
    ),
    "plain": ButtonColours(
        MIDNIGHT.surface,
        MIDNIGHT.hover,
        MIDNIGHT.accent_background,
        MIDNIGHT.text,
        "",
        MIDNIGHT.surface,
        MIDNIGHT.disabled,
    ),
}
# Space beside the text, per kind; every kind is equally tall.
BUTTON_PADDING: Final = {"accent": 20, "ghost": 16, "plain": 16}


class RoundedButton(tk.Canvas):
    """A button with rounded corners that behaves like a ttk button.

    It can be pressed with the mouse, or with Space and Return when it
    has the keyboard focus; ``state``/``instate`` handle ``disabled``.
    """

    def __init__(
        self,
        master: tk.Misc,
        text: str,
        command: Callable[[], None],
        kind: ButtonKind = "plain",
        background: str | None = None,
    ) -> None:
        """Create the button.

        Args:
            master: The parent widget.
            text: The text on the button.
            command: Called when the button is pressed.
            kind: ``accent`` for the main action, ``ghost`` for an outline
                button, ``plain`` for the rest.
            background: The colour around the corners; the page colour if
                not given.
        """
        super().__init__(
            master,
            background=background or MIDNIGHT.background,
            highlightthickness=0,
            borderwidth=0,
            takefocus=1,
            cursor="hand2",
        )
        self.command = command
        self._colours = BUTTON_COLOURS[kind]
        self._padding = BUTTON_PADDING[kind]
        self._text = text
        self._fits: tuple[str, ...] = ()
        self._disabled = False
        self._hovered = False
        self._pressed = False
        self._focused = False
        self._bind_events()
        self._resize()

    @property
    def text(self) -> str:
        """The text on the button."""
        return self._text

    @property
    def fill(self) -> str:
        """The button's colour right now."""
        colours = self._colours
        if self._disabled:
            return colours.disabled_fill
        if self._pressed:
            return colours.pressed
        return colours.hover if self._hovered else colours.fill

    def fit(self, texts: Sequence[str]) -> None:
        """Stay wide enough for ``texts`` too, so the width never changes."""
        self._fits = tuple(texts)
        self._resize()

    def set_text(self, text: str) -> None:
        """Show another text (the button resizes to fit it)."""
        self._text = text
        self._resize()

    def invoke(self) -> None:
        """Press the button, unless it is disabled."""
        if not self._disabled:
            self.command()

    def state(self, flags: Sequence[str]) -> None:
        """Set ``disabled`` or ``!disabled``, like a ttk widget."""
        for flag in flags:
            if flag in {"disabled", "!disabled"}:
                self._disabled = flag == "disabled"
        self.configure(cursor="arrow" if self._disabled else "hand2")
        self._draw()

    def instate(self, flags: Sequence[str]) -> bool:
        """Whether every flag (``disabled`` or ``!disabled``) holds."""
        return all(
            self._disabled == (flag == "disabled")
            for flag in flags
            if flag in {"disabled", "!disabled"}
        )

    def _bind_events(self) -> None:
        """Mouse, keyboard and focus."""
        self.bind("<Enter>", lambda _event: self._set_hover(True))
        self.bind("<Leave>", lambda _event: self._set_hover(False))
        self.bind("<ButtonPress-1>", lambda _event: self._set_pressed(True))
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<space>", lambda _event: self.invoke())
        self.bind("<Return>", lambda _event: self.invoke())
        self.bind("<FocusIn>", lambda _event: self._set_focus(True))
        self.bind("<FocusOut>", lambda _event: self._set_focus(False))
        self.bind("<Configure>", lambda _event: self._draw(), add="+")

    def _resize(self) -> None:
        """Make the button as large as its text plus the padding."""
        text_font = font.nametofont(BODY_FONT, root=self)
        widest = max(map(text_font.measure, (self._text, *self._fits)))
        width = widest + 2 * self._padding
        self.configure(width=width, height=button_height(self))
        self._draw()

    def _draw(self) -> None:
        """Draw the shape and the text in the current colours."""
        self.delete("all")
        width = max(self.winfo_width(), int(self.cget("width")))
        height = max(self.winfo_height(), int(self.cget("height")))
        colours = self._colours
        outline = MIDNIGHT.accent if self._focused else colours.outline
        self.create_polygon(
            rounded_rectangle_points(1, 1, width - 1, height - 1, RADIUS),
            smooth=True,
            fill=self.fill,
            outline=outline,
            width=1,
        )
        text = colours.disabled_text if self._disabled else colours.text
        if self._hovered and not self._disabled and colours.outline:
            text = MIDNIGHT.text
        self.create_text(
            width / 2, height / 2, text=self._text, fill=text, font=BODY_FONT
        )

    def _set_hover(self, hovered: bool) -> None:
        self._hovered = hovered
        if not hovered:
            self._pressed = False
        self._draw()

    def _set_pressed(self, pressed: bool) -> None:
        self._pressed = pressed and not self._disabled
        self._draw()

    def _set_focus(self, focused: bool) -> None:
        self._focused = focused
        self._draw()

    def _on_release(self, event: "tk.Event[tk.Misc]") -> None:
        """Press when the mouse is let go over the button."""
        inside = 0 <= event.x < max(1, self.winfo_width()) and (
            0 <= event.y < max(1, self.winfo_height())
        )
        self._set_pressed(False)
        if inside:
            self.invoke()
