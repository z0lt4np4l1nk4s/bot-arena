"""Tests for the small rounded action tags of the match log."""

import unittest

from arena.gui.pills import pill_image, pill_spans
from arena.gui.theme import MIDNIGHT
from gui_support import hidden_root


class PillSpansTest(unittest.TestCase):
    def test_pill_spans_are_symmetric_and_rounded(self) -> None:
        spans = pill_spans(18, 10)
        self.assertEqual(len(spans), 10)
        self.assertEqual(spans, spans[::-1])
        widths = [last - first + 1 for first, last in spans]
        self.assertLess(widths[0], widths[5])
        self.assertEqual(widths[5], 18)
        for first, last in spans:
            self.assertEqual(first + last, 17)


class PillImageTest(unittest.TestCase):
    def test_pill_image_size(self) -> None:
        image = pill_image(hidden_root(self), MIDNIGHT.accent, 18, 10)
        self.assertEqual((image.width(), image.height()), (18, 10))

    def test_corners_are_transparent(self) -> None:
        image = pill_image(hidden_root(self), MIDNIGHT.accent, 18, 10)
        self.assertTrue(image.transparency_get(0, 0))
        self.assertFalse(image.transparency_get(9, 5))


if __name__ == "__main__":
    unittest.main()
