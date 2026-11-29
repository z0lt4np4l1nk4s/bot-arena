"""Tests for the suggestion list in the code editor."""

import tkinter as tk
import unittest

from arena.gui.code_editor import CodeEditor
from gui_support import hidden_root


class CompletionPopupTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = hidden_root(self)
        self.editor = CodeEditor(self.root)
        self.editor.pack()

    def type_text(self, text: str) -> None:
        """Insert text at the end and react to it as to typing."""
        self.editor.text_widget.insert("end-1c", text)
        self.editor.text_widget.mark_set("insert", "end-1c")
        self.editor.after_typing(text[-1])

    def shown(self) -> list[str]:
        popup = self.editor.completion_popup
        return list(popup.listbox.get(0, "end")) if popup.is_open else []

    def test_dot_opens_the_popup(self) -> None:
        self.type_text("state.me.")
        self.assertTrue(self.editor.completion_popup.is_open)
        self.assertIn("carrying", self.shown())

    def test_control_space_opens_the_popup(self) -> None:
        self.editor.text = "x = le"
        self.editor.text_widget.mark_set("insert", "end-1c")
        self.editor.show_completions()
        self.assertIn("len", self.shown())

    def test_enter_inserts_the_choice(self) -> None:
        self.type_text("state.me.carr")
        self.editor.show_completions()
        self.editor.completion_popup.accept()
        self.assertEqual(self.editor.text, "state.me.carrying")
        self.assertFalse(self.editor.completion_popup.is_open)

    def test_down_moves_the_choice(self) -> None:
        self.type_text("Action.")
        popup = self.editor.completion_popup
        first = popup.selected()
        popup.move(1)
        self.assertNotEqual(popup.selected(), first)

    def test_escape_closes(self) -> None:
        self.type_text("state.")
        self.editor.completion_popup.close()
        self.assertFalse(self.editor.completion_popup.is_open)

    def test_typing_filters(self) -> None:
        self.type_text("state.")
        self.type_text("tu")
        self.assertEqual(self.shown(), ["turn"])

    def test_nothing_to_suggest_closes_the_popup(self) -> None:
        self.type_text("state.")
        self.type_text("zzz")
        self.assertFalse(self.editor.completion_popup.is_open)

    def test_read_only_editor_has_no_popup(self) -> None:
        self.editor.set_read_only(True)
        self.editor.show_completions()
        self.assertFalse(self.editor.completion_popup.is_open)


class CompletionKeysTest(unittest.TestCase):
    """The popup reacts to the keys a user presses, not only to calls."""

    def setUp(self) -> None:
        self.root = hidden_root(self)
        # Key events only reach a window that can have the focus, so these
        # tests use a visible window instead of the hidden root.
        window = tk.Toplevel(self.root)
        self.editor = CodeEditor(window)
        self.editor.pack()
        self.text = self.editor.text_widget

    def start(self, source: str) -> None:
        """Show ``source`` with the cursor at its end and the text focused."""
        self.editor.text = source
        self.text.mark_set("insert", "end-1c")
        self.root.update()
        self.text.focus_force()
        self.root.update()

    def press(self, key: str, control: bool = False) -> None:
        """Press and release one key in the text."""
        modifier = "Control-" if control else ""
        self.text.event_generate(f"<{modifier}KeyPress-{key}>", when="now")
        self.text.event_generate(f"<{modifier}KeyRelease-{key}>", when="now")
        self.root.update()

    @property
    def popup_open(self) -> bool:
        return self.editor.completion_popup.is_open

    def test_control_space_stays_open_after_the_keys_are_released(
        self,
    ) -> None:
        self.start("x = state.me.ca")
        self.press("space", control=True)
        self.assertTrue(self.popup_open)

    def test_return_accepts_while_open(self) -> None:
        self.start("x = state.me.ca")
        self.press("space", control=True)
        self.press("Return")
        self.assertEqual(self.editor.text, "x = state.me.carrying")
        self.assertFalse(self.popup_open)

    def test_tab_accepts_while_open(self) -> None:
        self.start("x = state.me.ca")
        self.press("space", control=True)
        self.press("Tab")
        self.assertEqual(self.editor.text, "x = state.me.carrying")

    def test_return_and_tab_edit_normally_while_closed(self) -> None:
        self.start("def go():")
        self.press("Return")
        self.press("Tab")
        self.assertEqual(self.editor.text, "def go():\n        ")

    def test_down_moves_the_choice_not_the_cursor(self) -> None:
        self.start("x = Action.")
        self.press("space", control=True)
        first = self.editor.completion_popup.selected()
        self.press("Down")
        self.assertTrue(self.popup_open)
        self.assertNotEqual(self.editor.completion_popup.selected(), first)
        self.assertEqual(self.text.index("insert"), "1.11")
        self.press("Up")
        self.assertEqual(self.editor.completion_popup.selected(), first)

    def test_escape_key_closes(self) -> None:
        self.start("x = state.")
        self.press("space", control=True)
        self.press("Escape")
        self.assertFalse(self.popup_open)

    def test_showing_another_text_closes(self) -> None:
        # Choosing another bot in the editor replaces the whole text.
        self.start("x = state.")
        self.press("space", control=True)
        self.editor.text = "y = 1"
        self.assertFalse(self.popup_open)

    def test_a_click_elsewhere_in_the_window_closes(self) -> None:
        self.start("x = state.")
        self.press("space", control=True)
        outside = tk.Frame(self.editor.winfo_toplevel())
        outside.pack()
        self.root.update()
        outside.event_generate("<ButtonPress-1>", when="now")
        self.assertFalse(self.popup_open)

    def test_the_mouse_wheel_does_not_close(self) -> None:
        self.start("x = state.")
        self.press("space", control=True)
        self.text.event_generate("<ButtonPress-4>", when="now")
        self.assertTrue(self.popup_open)

    def test_moving_the_cursor_closes_and_never_corrupts(self) -> None:
        self.start("x = state.me.ca")
        self.press("space", control=True)
        self.press("Left")
        self.assertFalse(self.popup_open)
        self.press("Return")
        self.assertNotIn("carrying", self.editor.text)
        self.assertTrue(self.editor.text.startswith("x = state.me.c"))


if __name__ == "__main__":
    unittest.main()
