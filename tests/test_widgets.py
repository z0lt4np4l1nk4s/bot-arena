"""Tests for the custom widgets: segmented switch, card and side menu."""

import tkinter as tk
import unittest

from applications import wait_for
from arena.gui.icons import IconName
from arena.gui.rounded import RoundedPanel
from arena.gui.theme import MIDNIGHT
from arena.gui.tooltip import Tooltip, tooltip_left
from arena.gui.widgets import (
    AutoScrollbar,
    Card,
    SegmentedSwitch,
    SideMenu,
    is_digits,
)
from gui_support import click, hidden_root, item_option, run_binding


class SegmentedSwitchTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = hidden_root(self)
        self.changes: list[str] = []
        self.switch = SegmentedSwitch(
            self.root, ["Duel", "Solo"], self.changes.append
        )

    def test_first_option_is_selected_by_default(self) -> None:
        self.assertEqual(self.switch.selected, "Duel")

    def test_switch_calls_back_only_on_change(self) -> None:
        self.switch.select("Duel")
        self.assertEqual(self.changes, [])
        self.switch.select("Solo")
        self.switch.select("Solo")
        self.assertEqual(self.changes, ["Solo"])
        self.assertEqual(self.switch.selected, "Solo")

    def test_switch_click_selects(self) -> None:
        click(self.switch.labels["Solo"])
        self.assertEqual(self.switch.selected, "Solo")
        self.assertEqual(self.changes, ["Solo"])

    def test_switch_rejects_unknown_option(self) -> None:
        with self.assertRaises(ValueError):
            self.switch.select("Series")

    def test_selected_segment_uses_accent(self) -> None:
        self.switch.select("Solo")
        solo, duel = self.switch.labels["Solo"], self.switch.labels["Duel"]
        self.assertEqual(solo.cget("background"), MIDNIGHT.accent)
        self.assertEqual(duel.cget("background"), MIDNIGHT.surface)
        self.assertEqual(self.switch.segments["Solo"].fill, MIDNIGHT.accent)
        self.assertIsInstance(self.switch, RoundedPanel)

    def test_starting_selection_can_be_given(self) -> None:
        switch = SegmentedSwitch(
            self.root, ["Duel", "Solo"], self.changes.append, "Solo"
        )
        self.assertEqual(switch.selected, "Solo")
        self.assertEqual(self.changes, [])


class DigitsOnlyTest(unittest.TestCase):
    def test_only_whole_numbers_up_to_the_length(self) -> None:
        for text, allowed in (
            ("", True),
            ("0", True),
            ("1234567890123456789", True),
            ("12345678901234567890", False),
            ("12a", False),
            ("-1", False),
            ("²", False),
        ):
            with self.subTest(text=text):
                self.assertIs(is_digits(text, 19), allowed)


class AutoScrollbarTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = hidden_root(self)

    def test_grid_scrollbar_hides_when_all_fits(self) -> None:
        frame = tk.Frame(self.root)
        bar = AutoScrollbar(frame, orient="vertical")
        bar.grid(row=0, column=0, sticky="ns")
        bar.set(0.0, 1.0)
        self.assertEqual(bar.winfo_manager(), "")
        bar.set(0.2, 0.6)
        self.assertEqual(bar.winfo_manager(), "grid")

    def test_pack_scrollbar_hides_and_comes_back(self) -> None:
        frame = tk.Frame(self.root)
        bar = AutoScrollbar(frame, orient="vertical")
        bar.pack(side="right", fill="y")
        bar.set(0.0, 1.0)
        self.assertEqual(bar.winfo_manager(), "")
        bar.set(0.0, 0.5)
        self.assertEqual(bar.winfo_manager(), "pack")
        self.assertEqual(bar.pack_info()["side"], "right")


class TooltipTest(unittest.TestCase):
    def test_tooltip_shows_after_hovering_and_hides(self) -> None:
        root = hidden_root(self)
        label = tk.Label(root, text="x")
        tip = Tooltip(label, "Next turn")
        run_binding(label, "<Enter>")
        self.assertTrue(wait_for(lambda: tip.shown, 3, root.update))
        self.assertEqual(tip.label.cget("text"), "Next turn")
        run_binding(label, "<Leave>")
        self.assertFalse(tip.shown)


class TooltipPlaceTest(unittest.TestCase):
    def test_tooltip_stays_on_the_screen(self) -> None:
        self.assertEqual(tooltip_left(1900, 120, 1920), 1788)
        self.assertEqual(tooltip_left(100, 120, 1920), 100)


class CardTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = hidden_root(self)

    def test_card_has_title_and_body(self) -> None:
        card = Card(self.root, "Blue bot")
        self.assertEqual(card.title_label.cget("text"), "BLUE BOT")
        self.assertIs(card.body.master, card.inner)

    def test_card_is_rounded(self) -> None:
        card = Card(self.root, "Blue bot")
        self.assertIsInstance(card, RoundedPanel)
        self.assertEqual(card.fill, MIDNIGHT.surface)

    def test_card_stripe_colour(self) -> None:
        card = Card(self.root, "Red bot", stripe=MIDNIGHT.red)
        self.assertEqual(card.stripe_colour, MIDNIGHT.red)
        fills = {item_option(card, item, "fill") for item in card.find_all()}
        self.assertIn(MIDNIGHT.red, fills)

    def test_stripe_shows_on_one_edge_only(self) -> None:
        card = Card(self.root, "Red bot", stripe=MIDNIGHT.red)
        _, top_edge, right, bottom = card.bbox("shape")
        middle = (top_edge + bottom) // 2
        items = card.find_overlapping(right - 3, middle, right - 3, middle)
        top = [item for item in items if "shape" in card.gettags(item)][-1]
        self.assertEqual(item_option(card, top, "fill"), MIDNIGHT.surface)

    def test_card_without_stripe(self) -> None:
        self.assertIsNone(Card(self.root, "Bot").stripe_colour)


class SideMenuTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = hidden_root(self)
        self.chosen: list[str] = []
        self.menu = SideMenu(self.root, self.chosen.append)
        self.menu.add_item("play", "Play", IconName.PLAY)
        self.menu.add_item("history", "History", IconName.HISTORY)

    def test_menu_lists_titles_in_order(self) -> None:
        self.assertEqual(self.menu.titles, ["Play", "History"])
        self.assertIsNone(self.menu.selected)

    def test_menu_invoke_selects_and_calls_back(self) -> None:
        self.menu.invoke("history")
        self.assertEqual(self.menu.selected, "history")
        self.assertEqual(self.chosen, ["history"])

    def test_menu_select_does_not_call_back(self) -> None:
        self.menu.select("history")
        self.assertEqual(self.menu.selected, "history")
        self.assertEqual(self.chosen, [])

    def test_menu_items_are_roomy(self) -> None:
        self.root.update_idletasks()
        self.assertGreaterEqual(self.menu.items["play"].winfo_reqheight(), 48)
        self.assertGreaterEqual(int(self.menu.cget("width")), 200)

    def test_selected_item_uses_accent_background(self) -> None:
        self.menu.select("play")
        self.assertEqual(
            self.menu.items["play"].fill, MIDNIGHT.accent_background
        )
        self.assertEqual(self.menu.items["history"].fill, MIDNIGHT.sidebar)

    def test_click_on_item_invokes_it(self) -> None:
        click(self.menu.items["history"])
        self.assertEqual(self.chosen, ["history"])

    def test_unknown_item_is_rejected(self) -> None:
        with self.assertRaises(KeyError):
            self.menu.select("series")


if __name__ == "__main__":
    unittest.main()
