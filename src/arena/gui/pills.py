"""Small rounded tags (pills) drawn pixel by pixel into an image.

A table row can show an image in its first column; a pill in the colour
of the bot's action makes the match log easy to scan. The pill is drawn
with ``PhotoImage.put``, so no image files are needed.
"""

import math
import tkinter as tk
from typing import Final

PILL_WIDTH: Final = 18
PILL_HEIGHT: Final = 10


def pill_spans(width: int, height: int) -> list[tuple[int, int]]:
    """For each pixel row, the first and last column inside the pill.

    The ends are half circles as high as the pill.

    >>> pill_spans(8, 4)
    [(1, 6), (0, 7), (0, 7), (1, 6)]
    """
    radius = height / 2
    spans = []
    for row in range(height):
        distance = row + 0.5 - radius
        inset = radius - math.sqrt(max(0.0, radius**2 - distance**2))
        first = round(inset)
        spans.append((first, width - 1 - first))
    return spans


def pill_image(
    master: tk.Misc,
    colour: str,
    width: int = PILL_WIDTH,
    height: int = PILL_HEIGHT,
) -> tk.PhotoImage:
    """A pill in ``colour``; the pixels around it stay transparent."""
    image = tk.PhotoImage(master=master, width=width, height=height)
    for row, (first, last) in enumerate(pill_spans(width, height)):
        image.put(colour, to=(first, row, last + 1, row + 1))
    return image
