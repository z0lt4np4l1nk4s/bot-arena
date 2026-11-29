"""Tests for the rounded panel and the rounded button."""

import tkinter as tk
import unittest

from arena.gui.rounded import (
    RoundedButton,
    RoundedPanel,
    rounded_rectangle_points,
)
from arena.gui.theme import MIDNIGHT
from gui_support import hidden_root, run_binding


class PointsTest(unittest.TestCase):
    def test_points_form_a_closed_shape_inside_the_box(self) -> None:
        points = rounded_rectangle_points(10, 20, 110, 70, 8)
        self.assertEqual(len(points) % 2, 0)
        xs, ys = points[0::2], points[1::2]
        self.assertGreaterEqual(min(xs), 10)
        self.assertLessEqual(max(xs), 110)
        self.assertGreaterEqual(min(ys), 20)
        self.assertLessEqual(max(ys), 70)

    def test_radius_is_clamped_for_small_boxes(self) -> None:
        small = rounded_rectangle_points(0, 0, 10, 6, 8)
        same = rounded_rectangle_points(0, 0, 10, 6, 3)
        self.assertEqual(small, same)


class RoundedPanelTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = hidden_root(self)

    def test_panel_follows_inner_size(self) -> None:
        panel = RoundedPanel(self.root, fill=MIDNIGHT.surface, padding=10)
        label = tk.Label(panel.inner, text="A rather long label text")
        label.pack()
        self.root.update_idletasks()
        self.assertGreaterEqual(
            panel.winfo_reqwidth(), label.winfo_reqwidth() + 20
        )
        self.assertGreaterEqual(
            panel.winfo_reqheight(), label.winfo_reqheight() + 20
        )

    def test_panel_corners_are_cut_off(self) -> None:
        # The corner pixel lies outside the rounded shape; the middle of
        # the top edge lies inside it.
        panel = RoundedPanel(self.root, fill=MIDNIGHT.surface, padding=20)
        right = panel.bbox("shape")[2]
        self.assertEqual(panel.find_overlapping(1, 1, 1, 1), ())
        self.assertNotEqual(
            panel.find_overlapping(right // 2, 1, right // 2, 1), ()
        )

    def test_points_do_not_reach_the_corners(self) -> None:
        points = rounded_rectangle_points(0, 0, 100, 50, 8)
        corners = {(0, 0), (100, 0), (100, 50), (0, 50)}
        pairs = list(zip(points[0::2], points[1::2], strict=True))
        for corner in corners:
            with self.subTest(corner=corner):
                # A corner may be a control point, but only once: a doubled
                # point would pull the curve into the sharp corner.
                self.assertLessEqual(pairs.count(corner), 1)

    def test_panel_set_fill_recolours_inner(self) -> None:
        panel = RoundedPanel(self.root, fill=MIDNIGHT.surface)
        panel.set_fill(MIDNIGHT.accent)
        self.assertEqual(panel.fill, MIDNIGHT.accent)
        self.assertEqual(panel.inner.cget("background"), MIDNIGHT.accent)


class RoundedButtonTest(unittest.TestCase):
    def setUp(self) -> None:
        self.calls: list[str] = []
        self.button = RoundedButton(
            hidden_root(self), "Run", lambda: self.calls.append("run")
        )

    def test_button_invoke_calls_command(self) -> None:
        self.button.invoke()
        self.assertEqual(self.calls, ["run"])

    def test_disabled_button_ignores_invoke_and_reports_state(self) -> None:
        self.button.state(["disabled"])
        self.assertTrue(self.button.instate(["disabled"]))
        self.button.invoke()
        self.assertEqual(self.calls, [])
        self.button.state(["!disabled"])
        self.assertTrue(self.button.instate(["!disabled"]))
        self.button.invoke()
        self.assertEqual(self.calls, ["run"])

    def test_button_text_can_change(self) -> None:
        self.assertEqual(self.button.text, "Run")
        self.button.set_text("Start run")
        self.assertEqual(self.button.text, "Start run")

    def test_space_key_invokes(self) -> None:
        run_binding(self.button, "<space>")
        self.assertEqual(self.calls, ["run"])

    def test_click_invokes(self) -> None:
        run_binding(self.button, "<ButtonRelease-1>")
        self.assertEqual(self.calls, ["run"])

    def test_accent_button_uses_accent_fill(self) -> None:
        button = RoundedButton(
            hidden_root(self), "Go", lambda: None, kind="accent"
        )
        self.assertEqual(button.fill, MIDNIGHT.accent)


if __name__ == "__main__":
    unittest.main()
