"""Tests for the dark dialogs: names, new bots and questions."""

import tkinter as tk
import unittest
from unittest import mock

from applications import wait_for
from arena.errors import BotFileError
from arena.gui.dialogs import (
    DIALOG_MIN_HEIGHT,
    DIALOG_MIN_WIDTH,
    ConfirmDialog,
    NameDialog,
    NewBot,
    NewBotDialog,
)
from arena.gui.theme import MIDNIGHT
from gui_support import hidden_root, run_binding


def checked(name: str) -> str:
    """Accept names that start with a letter; strip spaces."""
    stripped = name.strip()
    if not stripped[:1].isalpha():
        raise BotFileError("a bot name starts with a letter")
    return stripped


class NameDialogTest(unittest.TestCase):
    def setUp(self) -> None:
        self.dialog = NameDialog(hidden_root(self), "Rename", "old", checked)

    def test_starts_with_the_initial_name(self) -> None:
        self.assertEqual(self.dialog.name_entry.get(), "old")

    def test_name_dialog_returns_cleaned_name(self) -> None:
        self.dialog.name_entry.delete(0, "end")
        self.dialog.name_entry.insert(0, "  fresh ")
        self.dialog.accept()
        self.assertEqual(self.dialog.result, "fresh")

    def test_name_dialog_shows_validation_error_and_stays_open(self) -> None:
        self.dialog.name_entry.delete(0, "end")
        self.dialog.name_entry.insert(0, "9lives")
        self.dialog.accept()
        self.assertIsNone(self.dialog.result)
        self.assertIn("starts with a letter", self.dialog.error_label["text"])
        self.assertTrue(self.dialog.winfo_exists())

    def test_escape_cancels(self) -> None:
        run_binding(self.dialog, "<Escape>")
        self.assertIsNone(self.dialog.result)
        self.assertFalse(self.dialog.winfo_exists())

    def test_closing_the_window_cancels(self) -> None:
        close = self.dialog.protocol("WM_DELETE_WINDOW")
        self.dialog.tk.call(close)
        self.assertIsNone(self.dialog.result)
        self.assertFalse(self.dialog.winfo_exists())

    def test_dialog_is_dark(self) -> None:
        self.assertEqual(self.dialog.cget("background"), MIDNIGHT.background)


class NewBotDialogTest(unittest.TestCase):
    def setUp(self) -> None:
        self.dialog = NewBotDialog(hidden_root(self), checked)

    def test_new_bot_dialog_defaults_to_empty(self) -> None:
        self.assertEqual(self.dialog.template_switch.selected, "Empty")

    def test_new_bot_dialog_returns_name_and_template(self) -> None:
        self.dialog.name_entry.insert(0, "runner")
        self.dialog.template_switch.select("Hard")
        self.dialog.accept()
        self.assertEqual(self.dialog.result, NewBot("runner", "Hard"))

    def test_template_description_follows_the_choice(self) -> None:
        before = self.dialog.description_label["text"]
        self.dialog.template_switch.select("Medium")
        self.assertNotEqual(self.dialog.description_label["text"], before)

    def test_width_stays_when_the_template_changes(self) -> None:
        self.dialog.update_idletasks()
        widths = set()
        for template in ("Empty", "Easy", "Medium", "Hard"):
            self.dialog.template_switch.select(template)
            self.dialog.update_idletasks()
            widths.add(self.dialog.winfo_reqwidth())
        self.assertEqual(len(widths), 1, widths)

    def test_invalid_name_keeps_the_dialog_open(self) -> None:
        self.dialog.accept()
        self.assertIsNone(self.dialog.result)
        self.assertNotEqual(self.dialog.error_label["text"], "")


class ConfirmDialogTest(unittest.TestCase):
    def setUp(self) -> None:
        self.dialog = ConfirmDialog(
            hidden_root(self),
            "Unsaved changes",
            "Save changes to alpha?",
            [("Save", True), ("Don't save", False)],
        )

    def test_confirm_dialog_returns_chosen_value(self) -> None:
        self.dialog.choose(1)
        self.assertIs(self.dialog.result, False)
        self.assertFalse(self.dialog.winfo_exists())

    def test_return_picks_the_first_choice(self) -> None:
        run_binding(self.dialog, "<Return>")
        self.assertIs(self.dialog.result, True)

    def test_buttons_sit_at_the_bottom(self) -> None:
        row = self.dialog.nametowidget(self.dialog.buttons[0].winfo_parent())
        self.assertEqual(row.pack_info()["side"], "bottom")

    def test_cancel_gives_none(self) -> None:
        self.dialog.cancel()
        self.assertIsNone(self.dialog.result)

    def test_buttons_follow_the_choices(self) -> None:
        texts = [button.text for button in self.dialog.buttons]
        self.assertEqual(texts, ["Save", "Don't save", "Cancel"])


class ModalTest(unittest.TestCase):
    def test_grab_is_tried_again_until_the_window_is_shown(self) -> None:
        root = hidden_root(self)
        with mock.patch.object(
            NameDialog,
            "grab_set",
            side_effect=[tk.TclError("not viewable"), None],
        ) as grab:
            dialog = NameDialog(root, "Rename", "x", checked)
            self.assertTrue(
                wait_for(lambda: grab.call_count == 2, 3, root.update)
            )
        dialog.destroy()

    def test_title_bar_is_dark(self) -> None:
        with mock.patch("arena.gui.dialogs.use_dark_title_bar") as dark:
            dialog = NameDialog(hidden_root(self), "Rename", "x", checked)
        dark.assert_called_once_with(dialog)
        dialog.destroy()


class SizeTest(unittest.TestCase):
    def test_every_dialog_has_the_same_minimum_size(self) -> None:
        root = hidden_root(self)
        dialogs = [
            NameDialog(root, "Rename", "x", checked),
            NewBotDialog(root, checked),
            ConfirmDialog(root, "Delete bot", "Delete?", [("Yes", True)]),
        ]
        for dialog in dialogs:
            with self.subTest(dialog=type(dialog).__name__):
                self.assertEqual(
                    tuple(dialog.minsize()),
                    (DIALOG_MIN_WIDTH, DIALOG_MIN_HEIGHT),
                )
            dialog.destroy()


class TransientTest(unittest.TestCase):
    def test_dialog_belongs_to_the_parent_window(self) -> None:
        root = hidden_root(self)
        window = tk.Toplevel(root)
        self.addCleanup(window.destroy)
        dialog = NameDialog(window, "Copy", "", checked)
        self.assertEqual(str(dialog.transient()), str(window))


if __name__ == "__main__":
    unittest.main()
