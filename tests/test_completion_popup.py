"""Tests for the suggestion list in the code editor."""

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


if __name__ == "__main__":
    unittest.main()
