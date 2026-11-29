"""Tests for the Editor page: managing, editing and checking bots."""

import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from applications import wait_for
from arena.bots.library import UserBotLibrary
from arena.gui.bot_list import BotEntry
from arena.gui.dialogs import NewBot
from arena.gui.editor_tab import CheckFunction, EditorTab
from arena.gui.theme import MIDNIGHT
from arena.runtime.bot_check import CheckResult
from gui_support import hidden_root, run_binding

ASK_NEW = "arena.gui.editor_tab.ask_new_bot"
ASK_NAME = "arena.gui.editor_tab.ask_name"
ASK_YES_NO = "arena.gui.editor_tab.ask_yes_no"
ASK_SAVE = "arena.gui.editor_tab.ask_save_changes"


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
        self.helps = 0
        self.root = hidden_root(self)
        self.tab = self.make_tab(self.check)
        self.tab.pack()

    def make_tab(self, check: CheckFunction) -> EditorTab:
        return EditorTab(
            self.root,
            self.library,
            check,
            self.count_change,
            self.count_help,
        )

    def check(self, name: str, text: str) -> CheckResult:
        self.checked.append((name, text))
        return self.check_result

    def count_change(self) -> None:
        self.changes += 1

    def count_help(self) -> None:
        self.helps += 1

    def message(self) -> str:
        """What the toast says (the editor has no message line)."""
        return str(self.tab.toast.message_label.cget("text"))

    def listed(self) -> list[str]:
        return [entry.name for entry in self.tab.bot_list.shown]

    def type_text(self, text: str) -> None:
        self.tab.editor.text_widget.insert("end", text)
        self.tab.editor.refresh_now()

    def wait_for_check(self, tab: EditorTab | None = None) -> bool:
        shown = tab or self.tab
        return wait_for(
            lambda: shown.check_button.instate(["!disabled"]),
            5,
            self.root.update,
        )

    def test_lists_builtins_first_then_user_bots(self) -> None:
        self.assertEqual(
            self.listed(), ["Easy", "Medium", "Hard", "alpha", "beta"]
        )

    def test_no_message_line_under_the_code(self) -> None:
        # Notes like "Created x." are not needed; problems show in the
        # toast, so the code reaches the bottom of the page.
        self.assertFalse(hasattr(self.tab, "message_label"))

    def test_creating_a_bot_shows_no_note(self) -> None:
        with mock.patch(ASK_NEW, return_value=NewBot("fresh", "Empty")):
            self.tab.new_button.invoke()
        self.assertEqual(self.tab.toast.state, "hidden")

    def test_errors_show_in_the_toast(self) -> None:
        with mock.patch(ASK_NEW, return_value=NewBot("../x", "Empty")):
            self.tab.new_button.invoke()
        self.assertEqual(self.tab.toast.state, "error")

    def test_editor_starts_with_an_editable_draft(self) -> None:
        self.assertIsNone(self.tab.current_name)
        self.assertIn("def decide", self.tab.editor.text)
        self.tab.editor.text_widget.insert("1.0", "# typed\n")
        self.assertIn("# typed", self.tab.editor.text)
        self.assertEqual(self.tab.save_button.text, "Save as bot")
        self.assertNotEqual(self.tab.save_button.winfo_manager(), "")

    def test_draft_is_saved_as_a_new_bot(self) -> None:
        self.tab.editor.text_widget.insert("1.0", "# mine\n")
        with mock.patch(ASK_NAME, return_value="drafted"):
            self.tab.save_button.invoke()
        self.assertIn("drafted", self.library.names())
        text = self.library.read("drafted")
        self.assertIn("# mine", text)
        self.assertIn('name = "drafted"', text)
        self.assertEqual(self.tab.current_name, "drafted")

    def test_draft_can_be_checked(self) -> None:
        self.tab.check_button.invoke()
        self.assertTrue(self.wait_for_check())
        self.assertEqual(len(self.checked), 1)

    def test_saving_checks_the_bot(self) -> None:
        self.tab.select_bot("alpha")
        self.type_text("c = 3\n")
        self.tab.save_button.invoke()
        self.assertTrue(self.wait_for_check())
        self.assertEqual(self.checked, [("alpha", "a = 1\nc = 3\n")])

    def test_builtin_bot_is_read_only(self) -> None:
        self.tab.select_bot("Hard")
        self.assertIn("class HardBot", self.tab.editor.text)
        self.assertTrue(self.tab.check_button.instate(["disabled"]))
        self.assertTrue(self.tab.tidy_button.instate(["disabled"]))
        self.tab.editor.text_widget.insert("1.0", "typed")
        self.assertNotIn("typed", self.tab.editor.text)
        self.assertFalse(self.tab.has_unsaved_changes)
        self.assertEqual(self.tab.save_button.winfo_manager(), "")

    def test_selecting_a_user_bot_shows_its_text(self) -> None:
        self.tab.select_bot("beta")
        self.assertEqual(self.tab.current_name, "beta")
        self.assertEqual(self.tab.editor.text, "b = 2\n")
        self.assertTrue(self.tab.check_button.instate(["!disabled"]))

    def test_row_click_opens_the_bot(self) -> None:
        self.tab.bot_list.on_open(BotEntry("beta", False))
        self.assertEqual(self.tab.current_name, "beta")

    def test_save_button_only_with_changes(self) -> None:
        self.tab.select_bot("alpha")
        self.assertEqual(self.tab.save_button.winfo_manager(), "")
        self.type_text("c = 3\n")
        self.assertNotEqual(self.tab.save_button.winfo_manager(), "")
        self.assertIn("●", str(self.tab.title_label.cget("text")))
        self.tab.save_button.invoke()
        self.assertEqual(self.tab.save_button.winfo_manager(), "")

    def test_save_writes_the_file(self) -> None:
        self.tab.select_bot("alpha")
        self.type_text("c = 3")
        self.assertTrue(self.tab.has_unsaved_changes)
        self.tab.save_button.invoke()
        self.assertEqual(self.library.read("alpha"), "a = 1\nc = 3")
        self.assertFalse(self.tab.has_unsaved_changes)

    def test_ctrl_s_saves(self) -> None:
        self.tab.select_bot("alpha")
        self.type_text("c = 3\n")
        run_binding(self.tab.editor.text_widget, "<Control-s>")
        self.assertEqual(self.library.read("alpha"), "a = 1\nc = 3\n")

    def test_new_bot_from_each_template(self) -> None:
        for template in ("Empty", "Hard"):
            with self.subTest(template=template):
                name = f"from_{template.lower()}"
                with mock.patch(ASK_NEW, return_value=NewBot(name, template)):
                    self.tab.new_button.invoke()
                self.assertIn(name, self.library.names())
                self.assertEqual(self.tab.current_name, name)
                self.assertIn(f'name = "{name}"', self.tab.editor.text)
        self.assertEqual(self.changes, 2)

    def test_cancelled_new_bot_does_nothing(self) -> None:
        with mock.patch(ASK_NEW, return_value=None):
            self.tab.new_button.invoke()
        self.assertEqual(self.library.names(), ["alpha", "beta"])
        self.assertEqual(self.changes, 0)

    def test_invalid_new_name_shows_error(self) -> None:
        with mock.patch(ASK_NEW, return_value=NewBot("../evil", "Empty")):
            self.tab.new_button.invoke()
        self.assertIn("starts with a letter", self.message())
        self.assertEqual(self.library.names(), ["alpha", "beta"])

    def test_copy_bot_from_its_row(self) -> None:
        with mock.patch(ASK_NAME, return_value="my_medium") as ask:
            self.tab.copy_bot("Medium")
        self.assertEqual(ask.call_args.args[2], "my_medium")
        text = self.library.read("my_medium")
        self.assertNotIn("register_builtin", text)
        self.assertIn('name = "my_medium"', text)
        self.assertEqual(self.tab.current_name, "my_medium")

    def test_rename_keeps_the_text(self) -> None:
        self.tab.select_bot("alpha")
        with mock.patch(ASK_NAME, return_value="gamma"):
            self.tab.rename_bot("alpha")
        self.assertEqual(self.library.names(), ["beta", "gamma"])
        self.assertEqual(self.library.read("gamma"), "a = 1\n")
        self.assertEqual(self.tab.current_name, "gamma")
        self.assertIn("gamma", self.listed())

    def test_rename_another_bot_keeps_the_open_one(self) -> None:
        self.tab.select_bot("alpha")
        with mock.patch(ASK_NAME, return_value="gamma"):
            self.tab.rename_bot("beta")
        self.assertEqual(self.library.names(), ["alpha", "gamma"])
        self.assertEqual(self.tab.current_name, "alpha")

    def test_delete_asks_and_removes(self) -> None:
        self.tab.select_bot("alpha")
        with mock.patch(ASK_YES_NO, return_value=False):
            self.tab.delete_bot("alpha")
        self.assertIn("alpha", self.library.names())
        with mock.patch(ASK_YES_NO, return_value=True):
            self.tab.delete_bot("alpha")
        self.assertEqual(self.library.names(), ["beta"])
        self.assertIsNone(self.tab.current_name)
        self.assertEqual(self.changes, 1)

    def test_deleting_the_open_bot_with_changes_asks_first(self) -> None:
        self.tab.select_bot("alpha")
        self.type_text("keep = 1\n")
        with mock.patch(ASK_YES_NO, return_value=False) as ask:
            self.tab.delete_bot("alpha")
        self.assertIn("unsaved", ask.call_args.args[2])
        self.assertIn("alpha", self.library.names())
        self.assertIn("keep = 1", self.tab.editor.text)

    def test_search_keeps_the_open_bot(self) -> None:
        self.tab.select_bot("alpha")
        self.tab.bot_list.search_entry.insert(0, "bet")
        self.assertEqual(self.listed(), ["beta"])
        self.assertEqual(self.tab.current_name, "alpha")
        self.tab.bot_list.search_entry.delete(0, "end")
        row = self.tab.bot_list.rows[BotEntry("alpha", False)]
        self.assertEqual(row.fill, MIDNIGHT.accent_background)

    def test_check_shows_toast_and_marks_error_line(self) -> None:
        self.check_result = CheckResult(False, "NameError: x", 1)
        self.tab.select_bot("alpha")
        self.tab.check_button.invoke()
        self.assertTrue(self.wait_for_check())
        self.assertEqual(self.checked, [("alpha", "a = 1\n")])
        toast = self.tab.toast
        self.assertEqual(toast.state, "error")
        self.assertIn("NameError: x", str(toast.message_label.cget("text")))
        self.assertEqual(toast.line_label.cget("text"), "line 1")
        ranges = self.tab.editor.text_widget.tag_ranges("error_line")
        self.assertEqual(str(ranges[0]), "1.0")

    def test_successful_check_shows_success_toast(self) -> None:
        self.tab.select_bot("alpha")
        self.tab.check_button.invoke()
        self.assertTrue(self.wait_for_check())
        self.assertEqual(self.tab.toast.state, "success")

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

        tab = self.make_tab(slow_check)
        tab.select_bot("alpha")
        tab.check_button.invoke()
        self.root.update()
        self.assertTrue(tab.check_button.instate(["disabled"]))
        self.assertEqual(tab.toast.state, "checking")
        tab.select_bot("beta")
        self.assertEqual(tab.current_name, "beta")
        release.set()
        self.assertTrue(self.wait_for_check(tab))
        # The user moved on to beta, so the result names the checked bot.
        self.assertEqual(
            str(tab.toast.message_label.cget("text")), "Check of alpha: ready"
        )

    def test_late_check_result_marks_nothing_on_another_bot(self) -> None:
        release = threading.Event()

        def slow_failing_check(name: str, text: str) -> CheckResult:
            release.wait(5)
            return CheckResult(False, "NameError: x", 1)

        tab = self.make_tab(slow_failing_check)
        tab.select_bot("alpha")
        tab.check_button.invoke()
        tab.select_bot("beta")
        release.set()
        self.assertTrue(self.wait_for_check(tab))
        # The toast names the checked bot and has no line link; nothing
        # is marked on the bot that is shown now.
        self.assertEqual(tab.toast.line_label.cget("text"), "")
        self.assertEqual(tab.editor.text_widget.tag_ranges("error_line"), ())
        message = str(tab.toast.message_label.cget("text"))
        self.assertIn("alpha", message)
        self.assertIn("NameError: x", message)

    def test_toast_sits_over_the_code_not_the_buttons(self) -> None:
        self.tab.select_bot("alpha")
        self.tab.toast.show_error("boom", 1)
        self.assertEqual(
            str(self.tab.toast.place_info().get("in")), str(self.tab.editor)
        )

    def test_rename_with_the_same_name_is_allowed(self) -> None:
        with mock.patch(ASK_NAME, return_value=None) as ask:
            self.tab.rename_bot("alpha")
        validate = ask.call_args.args[3]
        self.assertEqual(validate(" alpha "), "alpha")

    def test_renaming_the_open_bot_with_changes_asks_first(self) -> None:
        self.tab.select_bot("alpha")
        self.type_text("keep = 1\n")
        with (
            mock.patch(ASK_SAVE, return_value=None),
            mock.patch(ASK_NAME) as ask_name,
        ):
            self.tab.rename_bot("alpha")
        ask_name.assert_not_called()
        self.assertEqual(self.tab.current_name, "alpha")
        self.assertIn("keep = 1", self.tab.editor.text)
        self.assertTrue(self.tab.has_unsaved_changes)

    def test_failing_check_of_another_bot_names_that_bot(self) -> None:
        release = threading.Event()

        def broken_check(name: str, text: str) -> CheckResult:
            release.wait(5)
            raise RuntimeError("no process")

        tab = self.make_tab(broken_check)
        tab.select_bot("alpha")
        tab.check_button.invoke()
        tab.select_bot("beta")
        release.set()
        self.assertTrue(self.wait_for_check(tab))
        self.assertEqual(tab.toast.line_label.cget("text"), "")
        self.assertIn("alpha", str(tab.toast.message_label.cget("text")))

    def test_tidy_button_tidies(self) -> None:
        self.tab.select_bot("alpha")
        self.type_text("b = 2   ")
        self.tab.tidy_button.invoke()
        self.assertEqual(self.tab.editor.text, "a = 1\nb = 2\n")

    def test_help_button_calls_on_help(self) -> None:
        self.tab.help_button.invoke()
        self.assertEqual(self.helps, 1)

    def test_discarded_changes_are_not_left_on_screen(self) -> None:
        self.tab.select_bot("alpha")
        self.tab.editor.text_widget.insert("end", "thrown_away = 1\n")
        with (
            mock.patch(ASK_SAVE, return_value=False),
            mock.patch(ASK_NEW, return_value=None),
        ):
            self.tab.new_button.invoke()
        self.assertEqual(self.tab.editor.text, "a = 1\n")
        self.assertFalse(self.tab.has_unsaved_changes)

    def test_unreadable_bot_shows_an_error(self) -> None:
        path = self.library.path_of("legacy")
        path.write_bytes("# č\nx = 1\n".encode("cp1250"))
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
        row = self.tab.bot_list.rows[BotEntry("alpha", False)]
        self.assertEqual(row.fill, MIDNIGHT.accent_background)

    def test_new_bot_with_unsaved_changes_asks_first(self) -> None:
        self.tab.select_bot("alpha")
        self.tab.editor.text_widget.insert("end", "\nkeep = 1")
        with (
            mock.patch(ASK_SAVE, return_value=None),
            mock.patch(ASK_NEW) as ask_new,
        ):
            self.tab.new_button.invoke()
        ask_new.assert_not_called()


if __name__ == "__main__":
    unittest.main()
