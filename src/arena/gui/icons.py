"""Vector icons drawn in code, and a button that shows one.

Each icon is defined like an SVG path: polygons in a 24 by 24 box. A
button scales them to its size, so the icons stay sharp at any size and
need neither image files nor symbol fonts.
"""

import tkinter as tk
from collections.abc import Callable, Mapping
from enum import Enum
from types import MappingProxyType
from typing import Final, TypeAlias

from arena.gui.theme import MIDNIGHT
from arena.gui.tooltip import Tooltip

Polygon: TypeAlias = tuple[tuple[float, float], ...]

ICON_BOX: Final = 24
BUTTON_SIZE: Final = 28
NORMAL_BACKGROUND: Final = MIDNIGHT.surface
HOVER_BACKGROUND: Final = MIDNIGHT.border
PRESSED_BACKGROUND: Final = MIDNIGHT.accent_background
ICON_COLOUR: Final = MIDNIGHT.text
HOVER_ICON_COLOUR: Final = MIDNIGHT.accent_text
DISABLED_COLOUR: Final = MIDNIGHT.disabled


class IconName(Enum):
    """The icons the window uses."""

    FIRST = "first"
    PREVIOUS = "previous"
    PLAY = "play"
    PAUSE = "pause"
    NEXT = "next"
    LAST = "last"
    STOP = "stop"
    SOUND_ON = "sound_on"
    SOUND_OFF = "sound_off"
    VIEWER = "viewer"
    EDITOR = "editor"
    HISTORY = "history"
    SERIES = "series"
    LOG = "log"
    COPY = "copy"
    RENAME = "rename"
    DELETE = "delete"
    CLOSE = "close"
    SEARCH = "search"
    GUIDE = "guide"


def _rectangle(
    left: float, top: float, right: float, bottom: float
) -> Polygon:
    """A rectangle as a polygon."""
    return ((left, top), (right, top), (right, bottom), (left, bottom))


_SPEAKER: Final[Polygon] = (
    (3, 9), (8, 9), (13, 4), (13, 20), (8, 15), (3, 15),
)  # fmt: skip

_HOURGLASS: Final[Polygon] = (
    (5, 3), (19, 3), (19, 5), (13.5, 12), (19, 19),
    (19, 21), (5, 21), (5, 19), (10.5, 12), (5, 5),
)  # fmt: skip

ICONS: Final[Mapping[IconName, tuple[Polygon, ...]]] = MappingProxyType(
    {
        IconName.FIRST: (
            _rectangle(4, 5, 7, 19),
            ((20, 5), (20, 19), (8, 12)),
        ),
        # Two small triangles, so a step looks different from Play.
        IconName.PREVIOUS: (
            ((12, 6), (12, 18), (3, 12)),
            ((21, 6), (21, 18), (12, 12)),
        ),
        IconName.PLAY: (((7, 4), (7, 20), (20, 12)),),
        IconName.PAUSE: (_rectangle(6, 5, 10, 19), _rectangle(14, 5, 18, 19)),
        IconName.NEXT: (
            ((3, 6), (3, 18), (12, 12)),
            ((12, 6), (12, 18), (21, 12)),
        ),
        IconName.LAST: (
            ((4, 5), (4, 19), (16, 12)),
            _rectangle(17, 5, 20, 19),
        ),
        IconName.STOP: (_rectangle(6, 6, 18, 18),),
        IconName.SOUND_ON: (
            _SPEAKER,
            _rectangle(15.5, 9, 17, 15),
            _rectangle(19, 6, 20.5, 18),
        ),
        IconName.SOUND_OFF: (
            _SPEAKER,
            ((15, 9.5), (16.5, 8), (22, 14.5), (20.5, 16)),
            ((15, 14.5), (20.5, 8), (22, 9.5), (16.5, 16)),
        ),
        # A screen on a stand.
        IconName.VIEWER: (
            _rectangle(3, 4, 21, 16),
            _rectangle(10, 16, 14, 19),
            _rectangle(7, 19, 17, 21),
        ),
        # Code brackets: < >.
        IconName.EDITOR: (
            ((9, 5), (11, 7), (6, 12), (11, 17), (9, 19), (2, 12)),
            ((15, 5), (22, 12), (15, 19), (13, 17), (18, 12), (13, 7)),
        ),
        # An hourglass.
        IconName.HISTORY: (_HOURGLASS,),
        # A bar chart.
        IconName.SERIES: (
            _rectangle(4, 13, 8, 20),
            _rectangle(10, 8, 14, 20),
            _rectangle(16, 4, 20, 20),
        ),
        # Two sheets, one in front of the other.
        IconName.COPY: (
            _rectangle(3, 9, 13, 21),
            _rectangle(11, 3, 21, 13),
        ),
        # A pencil.
        IconName.RENAME: (
            ((4, 20), (4, 16), (15, 5), (19, 9), (8, 20)),
            ((16, 4), (18, 2), (22, 6), (20, 8)),
        ),
        # A bin with its lid.
        IconName.DELETE: (
            _rectangle(4, 5, 20, 7),
            _rectangle(9, 3, 15, 5),
            ((6, 8), (18, 8), (17, 21), (7, 21)),
        ),
        # A cross.
        IconName.CLOSE: (
            ((5, 7), (7, 5), (19, 17), (17, 19)),
            ((17, 5), (19, 7), (7, 19), (5, 17)),
        ),
        # A magnifying glass.
        IconName.SEARCH: (
            (
                (7, 3),
                (13, 3),
                (16, 6),
                (16, 12),
                (13, 15),
                (7, 15),
                (4, 12),
                (4, 6),
            ),
            ((14, 14), (16, 12), (21, 17), (19, 19)),
        ),
        # An open book.
        IconName.GUIDE: (
            ((3, 4), (11, 6), (11, 20), (3, 18)),
            ((13, 6), (21, 4), (21, 18), (13, 20)),
        ),
        # Lines of text.
        IconName.LOG: (
            _rectangle(4, 5, 20, 7),
            _rectangle(4, 11, 20, 13),
            _rectangle(4, 17, 14, 19),
        ),
    }
)


def scale_polygon(polygon: Polygon, size: int) -> list[float]:
    """Flat canvas coordinates of ``polygon`` drawn ``size`` pixels wide.

    >>> scale_polygon(((0, 0), (24, 12), (12, 24)), 12)
    [0.0, 0.0, 12.0, 6.0, 6.0, 12.0]
    """
    factor = size / ICON_BOX
    return [float(value * factor) for point in polygon for value in point]


def draw_icon(
    canvas: tk.Canvas,
    icon: IconName,
    size: int,
    colour: str,
    tag: str = "icon",
) -> None:
    """Draw ``icon`` on ``canvas``, ``size`` pixels wide.

    Args:
        canvas: Where to draw.
        icon: The icon.
        size: Width and height of the drawn icon in pixels.
        colour: The fill colour.
        tag: The tag every drawn polygon gets.
    """
    for polygon in ICONS[icon]:
        points = scale_polygon(polygon, size)
        canvas.create_polygon(points, fill=colour, outline="", tags=tag)


class IconButton(tk.Canvas):
    """A small square button showing a vector icon.

    It lightens under the mouse, darkens while pressed and turns grey
    and ignores clicks when disabled.
    """

    def __init__(
        self,
        master: tk.Misc,
        icon: IconName,
        command: Callable[[], None],
        tooltip: str,
        *,
        background: str | None = None,
    ) -> None:
        """Create the button.

        Args:
            master: The parent widget.
            icon: The icon to show.
            command: Called when the button is clicked.
            tooltip: A short description, shown by the parent on hover.
            background: The colour behind the icon; the surface colour
                if not given.
        """
        self._normal_background = (
            background if background is not None else NORMAL_BACKGROUND
        )
        super().__init__(
            master,
            width=BUTTON_SIZE,
            height=BUTTON_SIZE,
            background=self._normal_background,
            highlightthickness=0,
            cursor="hand2",
        )
        self.icon = icon
        self.command = command
        self.tooltip = tooltip
        self.enabled = True
        self._hovered = False
        self._size = BUTTON_SIZE
        self.bind("<Enter>", lambda _event: self._set_hover(True))
        self.bind("<Leave>", lambda _event: self._set_hover(False))
        # Made after the button's own bindings, which would replace its.
        self.tip = Tooltip(self, tooltip)
        self.bind("<ButtonPress-1>", lambda _event: self._press())
        self.bind("<ButtonRelease-1>", self._release)
        self._draw()

    def set_icon(self, icon: IconName) -> None:
        """Show a different icon (e.g. pause instead of play)."""
        if icon is not self.icon:
            self.icon = icon
            self._draw()

    def set_background(self, colour: str) -> None:
        """Use another colour behind the icon (e.g. on a selected row)."""
        self._normal_background = colour
        self.configure(background=colour)

    def set_enabled(self, enabled: bool) -> None:
        """Enable or disable the button."""
        self.enabled = enabled
        self.configure(cursor="hand2" if enabled else "arrow")
        self._draw()

    def invoke(self) -> None:
        """Run the command, unless the button is disabled."""
        if self.enabled:
            self.command()

    def _draw(self) -> None:
        """Draw the icon in the current colour."""
        self.delete("icon")
        # A small margin keeps the icon off the edges of the button.
        inner = self._size - 8
        if not self.enabled:
            colour = DISABLED_COLOUR
        else:
            colour = HOVER_ICON_COLOUR if self._hovered else ICON_COLOUR
        draw_icon(self, self.icon, inner, colour)
        self.move("icon", 4, 4)

    def _set_hover(self, hovered: bool) -> None:
        """Light up the button and its icon while the mouse is on it."""
        self._hovered = hovered and self.enabled
        self._set_background(
            HOVER_BACKGROUND if hovered else self._normal_background
        )
        self._draw()

    def _set_background(self, colour: str) -> None:
        """Change the background if the button is enabled."""
        if self.enabled:
            self.configure(background=colour)

    def _press(self) -> None:
        """Darken while the mouse button is down."""
        self._set_background(PRESSED_BACKGROUND)

    def _release(self, event: "tk.Event[tk.Misc]") -> None:
        """Click when released over the button."""
        inside = 0 <= event.x < self._size and 0 <= event.y < self._size
        self._set_background(
            HOVER_BACKGROUND if inside else self._normal_background
        )
        if inside:
            self.invoke()
