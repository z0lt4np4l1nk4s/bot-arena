"""Tests for the Editor tab: managing, editing and checking bots."""

import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from applications import wait_for
from arena.bots.library import UserBotLibrary
from arena.gui.editor_tab import EditorTab
from arena.runtime.bot_check import CheckResult
from gui_support import hidden_root

ASK_NAME = "arena.gui.editor_tab.simpledialog.askstring"
ASK_YES_NO = "arena.gui.editor_tab.messagebox.askyesno"
ASK_SAVE = "arena.gui.editor_tab.messagebox.askyesnocancel"


class EditorTabTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.library = UserBotLibrary(Path(folder.name) / "user_bots")
        self.library.create("alpha", "a = 1\n")
        self.library.create("beta", "b = 2\n")
        self.checked: list[tuple[str, str]] = []
        self.check_result = CheckResult(True, "Bot 'alpha' is ready to play.")
        self.changes = 0
        self.root = hidden_root(self)
        self.tab = EditorTab(
            self.root, self.library, self.check, self.count_change
        )
        self.tab.pack()

    def check(self, name: str, text: str) -> CheckResult:
        self.checked.append((name, text))
        return self.check_result

    def count_change(self) -> None:
        self.changes += 1

    def message(self) -> str:
        return str(self.tab.message_label.cget("text"))

    def listed(self) -> list[str]:
        return [
            str(self.tab.bot_list.item(item, "text"))
            for item in self.tab.bot_list.get_children()
        ]

    def wait_for_check(self) -> bool:
        return wait_for(
            lambda: self.tab.check_button.instate(["!disabled"]),
            5,
            self.root.update,
        )

    def test_lists_builtins_first_then_user_bots(self) -> None:
        self.assertEqual(
            self.listed(),
            [
                "Easy (built-in)",
                "Hard (built-in)",
                "Medium (built-in)",
                "alpha",
                "beta",
            ],
        )

    def test_builtin_bot_is_read_only(self) -> None:
        self.tab.select_bot("Hard")
        self.assertIn("class HardBot", self.tab.editor.text)
        for button in (
            self.tab.save_button,
            self.tab.rename_button,
            self.tab.delete_button,
            self.tab.check_button,
        ):
            self.assertTrue(button.instate(["disabled"]))
        self.tab.editor.text_widget.insert("1.0", "typed")
        self.assertNotIn("typed", self.tab.editor.text)
        self.assertFalse(self.tab.has_unsaved_changes)

    def test_selecting_a_user_bot_shows_its_text(self) -> None:
        self.tab.select_bot("beta")
        self.assertEqual(self.tab.current_name, "beta")
        self.assertEqual(self.tab.editor.text, "b = 2\n")
        self.assertTrue(self.tab.save_button.instate(["!disabled"]))

    def test_new_bot_from_template(self) -> None:
        with mock.patch(ASK_NAME, return_value="my_bot"):
            self.tab.new_button.invoke()
        self.assertIn("my_bot", self.library.names())
        self.assertEqual(self.tab.current_name, "my_bot")
        self.assertIn('name = "my_bot"', self.tab.editor.text)
        self.assertEqual(self.changes, 1)

    def test_cancelled_name_does_nothing(self) -> None:
        with mock.patch(ASK_NAME, return_value=None):
            self.tab.new_button.invoke()
        self.assertEqual(self.library.names(), ["alpha", "beta"])
        self.assertEqual(self.changes, 0)

    def test_invalid_new_name_shows_error(self) -> None:
        with mock.patch(ASK_NAME, return_value="../evil"):
            self.tab.new_button.invoke()
        self.assertIn("starts with a letter", self.message())
        self.assertEqual(self.library.names(), ["alpha", "beta"])

    def test_save_writes_the_file(self) -> None:
        self.tab.select_bot("alpha")
        self.tab.editor.text_widget.insert("end", "c = 3")
        self.tab.editor.refresh_now()
        self.assertTrue(self.tab.has_unsaved_changes)
        self.assertTrue(str(self.tab.title_label.cget("text")).endswith("*"))
        self.tab.save_button.invoke()
        self.assertEqual(self.library.read("alpha"), "a = 1\nc = 3")
        self.assertFalse(self.tab.has_unsaved_changes)

    def test_copy_builtin_creates_user_copy(self) -> None:
        self.tab.select_bot("Medium")
        with mock.patch(ASK_NAME, return_value="my_medium"):
            self.tab.copy_button.invoke()
        text = self.library.read("my_medium")
        self.assertNotIn("register_builtin", text)
        self.assertIn('name = "my_medium"', text)
        self.assertEqual(self.tab.current_name, "my_medium")

    def test_rename_keeps_the_text(self) -> None:
        self.tab.select_bot("alpha")
        with mock.patch(ASK_NAME, return_value="gamma"):
            self.tab.rename_button.invoke()
        self.assertEqual(self.library.names(), ["beta", "gamma"])
        self.assertEqual(self.library.read("gamma"), "a = 1\n")
        self.assertEqual(self.tab.current_name, "gamma")
        self.assertIn("gamma", self.listed())

    def test_delete_asks_and_removes(self) -> None:
        self.tab.select_bot("alpha")
        with mock.patch(ASK_YES_NO, return_value=False):
            self.tab.delete_button.invoke()
        self.assertIn("alpha", self.library.names())
        with mock.patch(ASK_YES_NO, return_value=True):
            self.tab.delete_button.invoke()
        self.assertEqual(self.library.names(), ["beta"])
        self.assertIsNone(self.tab.current_name)
        self.assertEqual(self.changes, 1)

    def test_check_shows_error_line(self) -> None:
        self.check_result = CheckResult(False, "NameError: x", 1)
        self.tab.select_bot("alpha")
        self.tab.check_button.invoke()
        self.assertTrue(self.wait_for_check())
        self.assertEqual(self.checked, [("alpha", "a = 1\n")])
        self.assertIn("NameError: x", self.message())
        self.assertIn("line 1", self.message())
        ranges = self.tab.editor.text_widget.tag_ranges("error_line")
        self.assertEqual(str(ranges[0]), "1.0")

    def test_check_uses_unsaved_text(self) -> None:
        self.tab.select_bot("alpha")
        self.tab.editor.text_widget.insert("end", "\nz = 9")
        self.tab.check_button.invoke()
        self.assertTrue(self.wait_for_check())
        self.assertEqual(self.checked, [("alpha", "a = 1\n\nz = 9")])
        self.assertEqual(self.library.read("alpha"), "a = 1\n")

    def test_check_runs_in_the_background(self) -> None:
        release = threading.Event()

        def slow_check(name: str, text: str) -> CheckResult:
            release.wait(5)
            return CheckResult(True, "ready")

        tab = EditorTab(self.root, self.library, slow_check, lambda: None)
        tab.select_bot("alpha")
        tab.check_button.invoke()
        self.root.update()
        self.assertTrue(tab.check_button.instate(["disabled"]))
        self.assertIn("Checking", str(tab.message_label.cget("text")))
        tab.select_bot("beta")
        self.assertEqual(tab.current_name, "beta")
        release.set()
        self.assertTrue(
            wait_for(
                lambda: tab.check_button.instate(["!disabled"]),
                5,
                self.root.update,
            )
        )
        # The user moved on to beta, so the result names the checked bot.
        self.assertEqual(
            str(tab.message_label.cget("text")), "Check of alpha: ready"
        )

    def test_late_check_result_does_not_mark_another_bot(self) -> None:
        release = threading.Event()

        def slow_failing_check(name: str, text: str) -> CheckResult:
            release.wait(5)
            return CheckResult(False, "NameError: x", 1)

        tab = EditorTab(
            self.root, self.library, slow_failing_check, lambda: None
        )
        tab.select_bot("alpha")
        tab.check_button.invoke()
        tab.select_bot("beta")
        release.set()
        self.assertTrue(
            wait_for(
                lambda: tab.check_button.instate(["!disabled"]),
                5,
                self.root.update,
            )
        )
        self.assertEqual(tab.editor.text_widget.tag_ranges("error_line"), ())
        message = str(tab.message_label.cget("text"))
        self.assertIn("alpha", message)
        self.assertIn("NameError: x", message)

    def test_discarded_changes_are_not_left_on_screen(self) -> None:
        self.tab.select_bot("alpha")
        self.tab.editor.text_widget.insert("end", "thrown_away = 1\n")
        with (
            mock.patch(ASK_SAVE, return_value=False),
            mock.patch(ASK_NAME, return_value=None),
        ):
            self.tab.new_button.invoke()
        self.assertEqual(self.tab.editor.text, "a = 1\n")
        self.assertFalse(self.tab.has_unsaved_changes)

    def test_unreadable_bot_shows_an_error(self) -> None:
        path = self.library.path_of("legacy")
        path.write_bytes("# \u010d\nx = 1\n".encode("cp1250"))
        self.tab.refresh()
        self.tab.select_bot("legacy")
        self.assertIn("legacy", self.message())
        self.assertNotEqual(self.tab.current_name, "legacy")

    def test_switching_with_unsaved_changes_asks(self) -> None:
        self.tab.select_bot("alpha")
        self.tab.editor.text_widget.insert("end", "\nsaved = True")
        with mock.patch(ASK_SAVE, return_value=True) as ask:
            self.tab.select_bot("beta")
        ask.assert_called_once()
        self.assertIn("saved = True", self.library.read("alpha"))
        self.tab.editor.text_widget.insert("end", "\nlost = True")
        with mock.patch(ASK_SAVE, return_value=False):
            self.tab.select_bot("alpha")
        self.assertNotIn("lost", self.library.read("beta"))
        self.assertEqual(self.tab.current_name, "alpha")

    def test_cancel_keeps_the_current_bot(self) -> None:
        self.tab.select_bot("alpha")
        self.tab.editor.text_widget.insert("end", "\nkeep = 1")
        with mock.patch(ASK_SAVE, return_value=None):
            self.tab.select_bot("beta")
            self.assertFalse(self.tab.confirm_discard())
        self.assertEqual(self.tab.current_name, "alpha")
        self.assertIn("keep = 1", self.tab.editor.text)
        self.assertEqual(self.tab.bot_list.selection(), ("user/alpha",))

    def test_new_bot_with_unsaved_changes_asks_first(self) -> None:
        self.tab.select_bot("alpha")
        self.tab.editor.text_widget.insert("end", "\nkeep = 1")
        with (
            mock.patch(ASK_SAVE, return_value=None),
            mock.patch(ASK_NAME) as ask_name,
        ):
            self.tab.new_button.invoke()
        ask_name.assert_not_called()


if __name__ == "__main__":
    unittest.main()
