"""Tests for the vector icons and the icon button."""

import tkinter as tk
import unittest

from applications import wait_for
from arena.gui.icons import (
    ICON_BOX,
    ICONS,
    IconButton,
    IconName,
    draw_icon,
    scale_polygon,
)
from arena.gui.theme import MIDNIGHT
from gui_support import hidden_root, item_option, run_binding


class IconShapeTest(unittest.TestCase):
    def test_every_icon_name_has_polygons(self) -> None:
        for name in IconName:
            with self.subTest(icon=name):
                self.assertGreater(len(ICONS[name]), 0)

    def test_polygons_fit_in_the_box(self) -> None:
        for name, polygons in ICONS.items():
            for polygon in polygons:
                with self.subTest(icon=name):
                    self.assertGreaterEqual(len(polygon), 3)
                    for x, y in polygon:
                        self.assertTrue(0 <= x <= ICON_BOX)
                        self.assertTrue(0 <= y <= ICON_BOX)

    def test_step_icons_differ_from_play(self) -> None:
        # One triangle for both Play and Next looked the same.
        for icon in (IconName.PREVIOUS, IconName.NEXT):
            with self.subTest(icon=icon):
                self.assertNotEqual(ICONS[icon], ICONS[IconName.PLAY])
                self.assertEqual(len(ICONS[icon]), 2)

    def test_menu_icons_exist(self) -> None:
        names = {icon.value for icon in IconName}
        for name in ("viewer", "editor", "history", "series", "log"):
            with self.subTest(icon=name):
                self.assertIn(name, names)

    def test_scale_polygon_doubles_at_48(self) -> None:
        polygon = ((0.0, 0.0), (12.0, 6.0), (24.0, 24.0))
        self.assertEqual(
            scale_polygon(polygon, 48),
            [0.0, 0.0, 24.0, 12.0, 48.0, 48.0],
        )


class IconButtonTest(unittest.TestCase):
    def setUp(self) -> None:
        self.calls: list[str] = []
        self.button = IconButton(
            hidden_root(self),
            IconName.PLAY,
            lambda: self.calls.append("pressed"),
            "Play",
        )

    def test_invoke_calls_the_command(self) -> None:
        self.button.invoke()
        self.assertEqual(self.calls, ["pressed"])

    def test_disabled_button_ignores_invoke(self) -> None:
        self.button.set_enabled(False)
        self.button.invoke()
        self.assertEqual(self.calls, [])
        self.button.set_enabled(True)
        self.button.invoke()
        self.assertEqual(self.calls, ["pressed"])

    def test_set_icon_redraws(self) -> None:
        self.button.set_icon(IconName.PAUSE)
        self.assertEqual(self.button.icon, IconName.PAUSE)
        shapes = self.button.find_withtag("icon")
        self.assertEqual(len(shapes), len(ICONS[IconName.PAUSE]))

    def test_icon_button_uses_given_background(self) -> None:
        button = IconButton(
            hidden_root(self),
            IconName.LOG,
            lambda: None,
            "Log",
            background=MIDNIGHT.sidebar,
        )
        self.assertEqual(button.cget("background"), MIDNIGHT.sidebar)

    def test_icon_button_has_a_tooltip(self) -> None:
        self.assertEqual(self.button.tip.text, "Play")

    def test_hovering_shows_the_tooltip(self) -> None:
        # The button's own hover handling must not replace the tooltip's.
        root = hidden_root(self)
        run_binding(self.button, "<Enter>")
        self.assertTrue(
            wait_for(lambda: self.button.tip.shown, 3, root.update)
        )
        run_binding(self.button, "<Leave>")
        self.assertFalse(self.button.tip.shown)

    def test_hovering_lights_up_the_icon(self) -> None:
        run_binding(self.button, "<Enter>")
        shape = self.button.find_withtag("icon")[0]
        self.assertEqual(
            item_option(self.button, shape, "fill"), MIDNIGHT.accent_text
        )
        run_binding(self.button, "<Leave>")
        shape = self.button.find_withtag("icon")[0]
        self.assertEqual(
            item_option(self.button, shape, "fill"), MIDNIGHT.text
        )

    def test_icon_button_default_background_is_surface(self) -> None:
        self.assertEqual(self.button.cget("background"), MIDNIGHT.surface)


class DrawIconTest(unittest.TestCase):
    def test_draw_icon_draws_every_polygon_in_colour(self) -> None:
        canvas = tk.Canvas(hidden_root(self), width=20, height=20)
        draw_icon(canvas, IconName.HISTORY, 20, MIDNIGHT.muted, "menu")
        shapes = canvas.find_withtag("menu")
        self.assertEqual(len(shapes), len(ICONS[IconName.HISTORY]))
        for shape in shapes:
            self.assertEqual(
                item_option(canvas, shape, "fill"), MIDNIGHT.muted
            )


if __name__ == "__main__":
    unittest.main()
