"""Tests for the main window: starting, watching and closing matches.

These tests play real (short) matches with bot processes.
"""

import tkinter as tk
import unittest
from pathlib import Path
from tkinter import ttk
from unittest import mock

from applications import add_broken_bot, make_application, wait_for
from arena.bots.library import template_source
from arena.bots.source import BotSource
from arena.gui.dialogs import ConfirmDialog, NewBot
from arena.gui.guide_page import GuidePage
from arena.gui.main_window import MainWindow, maximize, starting_geometry
from arena.gui.sounds import SilentSoundPlayer, SoundEffects
from arena.model.state import ModeKind
from arena.rules import Rules
from gui_support import hidden_root, run_binding
from recorded import record_match

RECORDED = record_match(turns=10)
MEDIUM = BotSource.builtin("Medium")
EASY = BotSource.builtin("Easy")
# Answers too late every turn, so its matches take a while.
SLOW = BotSource.from_file(Path(__file__).parent / "bot_files" / "slow.py")


def ttk_buttons(widget: tk.Misc) -> list[str]:
    """Every ttk button under ``widget``."""
    found = [str(widget)] if isinstance(widget, ttk.Button) else []
    for child in widget.winfo_children():
        found.extend(ttk_buttons(child))
    return found


class MaximizeTest(unittest.TestCase):
    def test_windows_style_zoom_first(self) -> None:
        window = mock.Mock()
        maximize(window)
        window.state.assert_called_once_with("zoomed")

    def test_falls_back_to_the_x11_attribute(self) -> None:
        window = mock.Mock()
        window.state.side_effect = tk.TclError("bad argument")
        maximize(window)
        window.attributes.assert_called_once_with("-zoomed", True)


class StartingGeometryTest(unittest.TestCase):
    def test_window_starts_at_most_of_the_screen_centred(self) -> None:
        self.assertEqual(
            starting_geometry(1920, 1080, (1100, 700)), "1632x918+144+81"
        )

    def test_small_screen_still_gets_the_minimum(self) -> None:
        self.assertEqual(
            starting_geometry(1280, 720, (1100, 700)), "1100x700+90+10"
        )


class MainWindowTest(unittest.TestCase):
    def open_window(self, rules: Rules | None = None) -> MainWindow:
        """A main window on a new top-level window of the test root."""
        self.root = hidden_root(self)
        self.application = (
            make_application(self) if rules is None
            else make_application(self, rules)
        )  # fmt: skip
        window = MainWindow(
            tk.Toplevel(self.root),
            self.application,
            SoundEffects(SilentSoundPlayer()),
        )
        self.addCleanup(self.close_window, window)
        return window

    def close_window(self, window: MainWindow) -> None:
        window.close()
        wait_for(lambda: window.closed, 15, self.root.update)

    def match_over(self, window: MainWindow) -> bool:
        """Whether the Play tab can start a new match again."""
        return not window.play_tab.start_button.instate(["disabled"])

    def test_started_match_opens_viewer_and_finishes(self) -> None:
        window = self.open_window()
        window.start_match(ModeKind.DUEL, MEDIUM, EASY, 3)
        self.assertTrue(window.play_tab.start_button.instate(["disabled"]))
        self.assertTrue(
            wait_for(lambda: self.match_over(window), 20, self.root.update)
        )
        self.assertEqual(window.current_tab, str(window.viewer))
        saved = self.application.repository.list_matches()
        self.assertEqual(len(saved), 1)
        self.assertEqual(window.viewer.match_id, saved[0].match_id)
        self.assertFalse(window.viewer.is_live)
        self.assertEqual(len(window.history_tab.table.get_children()), 1)

    def test_start_waits_until_the_match_thread_has_ended(self) -> None:
        # The slow bot is still thinking when the last turn ends, so the
        # match thread needs a moment to stop it after the result is in.
        window = self.open_window(
            Rules(
                turn_time_limit_ms=200,
                bot_kill_timeout_ms=600,
                duel_max_turns=2,
            )
        )
        window.start_match(ModeKind.DUEL, SLOW, EASY, 3)

        def result_shown() -> bool:
            text = str(window.play_tab.message_label.cget("text"))
            return text.startswith("Last match")

        self.assertTrue(wait_for(result_shown, 15, self.root.update))
        self.assertTrue(window.session.is_running)
        self.assertTrue(window.play_tab.start_button.instate(["disabled"]))
        self.assertTrue(
            wait_for(lambda: self.match_over(window), 10, self.root.update)
        )
        self.assertFalse(window.session.is_running)

    def test_failed_match_reports_error_and_enables_start(self) -> None:
        window = self.open_window()
        broken = BotSource.from_file(add_broken_bot(self.application))
        with mock.patch("arena.gui.main_window.show_error") as show_error:
            window.start_match(ModeKind.DUEL, broken, EASY, 3)
            self.assertTrue(
                wait_for(lambda: self.match_over(window), 10, self.root.update)
            )
        show_error.assert_called_once()
        message = str(window.play_tab.message_label.cget("text"))
        self.assertIn("SyntaxError", message)

    def test_closing_during_a_match_stops_it_and_destroys_the_root(
        self,
    ) -> None:
        long_rules = Rules(
            turn_time_limit_ms=200,
            bot_kill_timeout_ms=600,
            duel_max_turns=200,
        )
        window = self.open_window(long_rules)
        window.start_match(ModeKind.DUEL, SLOW, EASY, 3)
        wait_for(lambda: False, 1.0, self.root.update)
        window.close()
        self.assertTrue(wait_for(lambda: window.closed, 12, self.root.update))
        self.assertFalse(window.session.is_running)
        self.assertEqual(self.application.repository.list_matches(), [])

    def test_play_tab_lists_new_user_bots_when_shown(self) -> None:
        window = self.open_window()
        folder = self.application.settings.user_bots_folder
        (folder / "late_bot.py").write_text("", encoding="utf-8")
        window.show_tab(window.viewer)
        self.root.update()
        window.show_tab(window.play_tab)
        self.root.update()
        # The file is empty, so the bot is listed as having an error.
        self.assertIn(
            "late_bot (has an error)",
            window.play_tab.blue_combo.cget("values"),
        )

    def open_from_history(self, window: MainWindow) -> int:
        """Save the recorded match and open it from the History tab."""
        match_id = self.application.repository.save_match(RECORDED)
        history = window.history_tab
        history.refresh()
        history.table.selection_set(history.table.get_children()[0])
        history.open_selected()
        return match_id

    def test_opening_a_match_from_history_shows_it(self) -> None:
        window = self.open_window()
        match_id = self.open_from_history(window)
        self.assertEqual(window.current_tab, str(window.viewer))
        self.assertEqual(window.viewer.match_id, match_id)

    def test_deleting_the_open_match_clears_the_viewer(self) -> None:
        window = self.open_window()
        self.open_from_history(window)
        with mock.patch("arena.gui.history_tab.ask_yes_no", return_value=True):
            window.history_tab.delete_selected()
        self.assertIsNone(window.viewer.match_id)
        self.assertIsNone(window.viewer.playback)

    def test_history_is_read_again_when_shown(self) -> None:
        window = self.open_window()
        self.application.repository.save_match(RECORDED)
        window.show_tab(window.history_tab)
        self.root.update()
        self.assertEqual(len(window.history_tab.table.get_children()), 1)

    def test_tabs_are_in_spec_order(self) -> None:
        window = self.open_window()
        self.assertEqual(
            window.tab_titles,
            ["Play", "Viewer", "Editor", "History", "Series", "Guide"],
        )

    def test_guide_is_the_sixth_page(self) -> None:
        window = self.open_window()
        run_binding(window.window, "<Control-Key-6>")
        self.assertEqual(window.current_tab, str(window.guide_page))

    def test_editor_help_opens_the_guide(self) -> None:
        window = self.open_window()
        window.show_tab(window.editor_tab)
        window.editor_tab.help_button.invoke()
        self.assertEqual(window.current_tab, str(window.guide_page))

    def test_leaving_the_editor_closes_its_suggestions(self) -> None:
        # The suggestion list is a window of its own; left open, it would
        # float over the next page.
        window = self.open_window()
        window.show_tab(window.editor_tab)
        editor = window.editor_tab.editor
        editor.text_widget.insert("end", "\nAct")
        editor.text_widget.mark_set("insert", "end-1c")
        editor.show_completions()
        self.assertTrue(editor.completion_popup.is_open)
        window.show_tab(window.viewer)
        self.assertFalse(editor.completion_popup.is_open)
        # Otherwise closing the window asks to save the typed text.
        editor.mark_saved()

    def test_no_ttk_buttons_left_on_pages(self) -> None:
        window = self.open_window()
        pages = (
            window.play_tab,
            window.viewer,
            window.editor_tab,
            window.history_tab,
            window.series_tab,
        )
        for page in pages:
            with self.subTest(page=str(page)):
                self.assertEqual(ttk_buttons(page), [])

    def test_closing_while_a_dialog_is_open_waits(self) -> None:
        window = self.open_window()
        dialog = ConfirmDialog(
            window.window, "Question", "Sure?", [("Yes", 1)]
        )
        self.addCleanup(dialog.destroy)
        with mock.patch.object(
            window.window, "grab_current", return_value=dialog
        ):
            window.close()
        self.assertFalse(window.closed)
        self.assertTrue(window.window.winfo_exists())

    def test_menu_click_shows_page(self) -> None:
        window = self.open_window()
        window.menu.invoke("history")
        self.assertEqual(window.current_tab, str(window.history_tab))
        self.assertEqual(window.menu.selected, "history")

    def test_show_tab_selects_the_menu_item(self) -> None:
        window = self.open_window()
        window.show_tab(window.series_tab)
        self.assertEqual(window.menu.selected, "series")
        self.assertEqual(window.current_tab, str(window.series_tab))

    def test_hidden_pages_are_not_gridded(self) -> None:
        # Gridded pages under the shown one would still take keyboard
        # focus with Tab.
        window = self.open_window()
        window.show_tab(window.history_tab)
        for page in (
            window.play_tab,
            window.viewer,
            window.editor_tab,
            window.series_tab,
        ):
            with self.subTest(page=str(page)):
                self.assertEqual(page.winfo_manager(), "")
        self.assertEqual(window.history_tab.winfo_manager(), "grid")

    def test_other_pages_do_not_flash_at_start(self) -> None:
        # Only Play is put on screen while the window is built; the other
        # pages are only measured.
        with mock.patch.object(GuidePage, "grid") as grid:
            self.open_window()
        grid.assert_not_called()

    def test_play_is_shown_first(self) -> None:
        window = self.open_window()
        self.assertEqual(window.current_tab, str(window.play_tab))
        self.assertEqual(window.menu.selected, "play")

    def test_ctrl_number_switches_page(self) -> None:
        window = self.open_window()
        run_binding(window.window, "<Control-Key-3>")
        self.assertEqual(window.current_tab, str(window.editor_tab))
        run_binding(window.window, "<Control-Key-5>")
        self.assertEqual(window.current_tab, str(window.series_tab))

    def test_switching_pages_keeps_a_live_match_live(self) -> None:
        window = self.open_window()
        window.start_match(ModeKind.DUEL, SLOW, EASY, 3)
        self.assertTrue(
            wait_for(lambda: window.viewer.is_live, 20, self.root.update)
        )
        window.menu.invoke("history")
        self.root.update()
        window.menu.invoke("viewer")
        self.root.update()
        self.assertTrue(window.viewer.is_live)
        self.assertEqual(window.current_tab, str(window.viewer))

    def test_closing_during_a_series_stops_it(self) -> None:
        window = self.open_window()
        window.series_tab.matches_spinbox.delete(0, "end")
        window.series_tab.matches_spinbox.insert(0, "40")
        window.series_tab.start_button.invoke()
        self.assertTrue(window.series_tab.is_running)
        window.close()
        self.assertTrue(wait_for(lambda: window.closed, 30, self.root.update))
        self.assertFalse(window.series_tab.is_running)
        self.assertEqual(self.application.repository.list_series(), [])

    def test_new_bot_appears_in_play_tab(self) -> None:
        window = self.open_window()
        with mock.patch(
            "arena.gui.editor_tab.ask_new_bot",
            return_value=NewBot("fresh_bot", "Empty"),
        ):
            window.editor_tab.new_button.invoke()
        self.assertIn("fresh_bot", window.play_tab.blue_combo.cget("values"))

    def write_unsaved_bot(self, window: MainWindow) -> None:
        """Create a bot in the Editor tab and change it without saving."""
        self.application.library.create("draft", "x = 1\n")
        window.editor_tab.refresh()
        window.editor_tab.select_bot("draft")
        window.editor_tab.editor.text_widget.insert("end", "y = 2\n")

    def test_closing_with_unsaved_changes_asks(self) -> None:
        window = self.open_window()
        self.write_unsaved_bot(window)
        ask = "arena.gui.editor_tab.ask_save_changes"
        with mock.patch(ask, return_value=None):
            window.close()
        self.root.update()
        self.assertFalse(window.closed)
        with mock.patch(ask, return_value=False):
            window.close()
        self.assertTrue(wait_for(lambda: window.closed, 5, self.root.update))
        self.assertEqual(self.application.library.read("draft"), "x = 1\n")

    def test_check_from_the_window_uses_a_real_process(self) -> None:
        window = self.open_window()
        self.application.library.create(
            "checked", template_source("Empty", "checked")
        )
        editor = window.editor_tab
        editor.refresh()
        editor.select_bot("checked")
        editor.check_button.invoke()

        def message() -> str:
            return str(editor.toast.message_label.cget("text"))

        self.assertTrue(
            wait_for(lambda: "ready" in message(), 15, self.root.update)
        )
        self.assertEqual(editor.toast.state, "success")


if __name__ == "__main__":
    unittest.main()
