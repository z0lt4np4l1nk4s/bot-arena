"""Tests for the code editor widget."""

import unittest
import weakref

from arena.gui.code_editor import CodeEditor
from gui_support import hidden_root, remove_widgets

SOURCE = "def go():\n    return 1\n\n# done\nx = 2"


class CodeEditorTest(unittest.TestCase):
    def setUp(self) -> None:
        self.changes = 0
        self.editor = CodeEditor(hidden_root(self), self.count_change)
        self.editor.pack()

    def count_change(self) -> None:
        self.changes += 1

    def numbers(self) -> list[str]:
        """The line numbers shown next to the text."""
        shown = self.editor.line_numbers.get("1.0", "end-1c")
        return shown.split("\n")

    def test_text_round_trip(self) -> None:
        self.editor.text = SOURCE
        self.assertEqual(self.editor.text, SOURCE)

    def test_line_numbers_follow_the_text(self) -> None:
        self.editor.text = SOURCE
        self.assertEqual(self.numbers(), ["1", "2", "3", "4", "5"])
        self.editor.text_widget.insert("end", "\ny = 3")
        self.editor.refresh_now()
        self.assertEqual(self.numbers()[-1], "6")

    def test_line_numbers_cannot_be_edited(self) -> None:
        self.editor.text = SOURCE
        self.editor.line_numbers.insert("1.0", "x")
        self.assertEqual(self.numbers()[0], "1")

    def test_highlighting_tags_keywords(self) -> None:
        self.editor.text = SOURCE
        ranges = [
            str(index)
            for index in self.editor.text_widget.tag_ranges("keyword")
        ]
        self.assertEqual(ranges[:2], ["1.0", "1.3"])
        self.assertTrue(self.editor.text_widget.tag_ranges("comment"))

    def test_highlighting_follows_edits(self) -> None:
        self.editor.text = "x = 1"
        self.editor.text_widget.insert("end", "\nwhile x: pass")
        self.editor.refresh_now()
        keywords = self.editor.text_widget.tag_ranges("keyword")
        self.assertEqual(str(keywords[0]), "2.0")

    def test_error_line_is_marked_and_cleared(self) -> None:
        self.editor.text = SOURCE
        self.editor.show_error_line(2)
        ranges = [
            str(index)
            for index in self.editor.text_widget.tag_ranges("error_line")
        ]
        self.assertEqual(ranges, ["2.0", "3.0"])
        self.editor.show_error_line(None)
        self.assertEqual(self.editor.text_widget.tag_ranges("error_line"), ())

    def test_new_text_clears_the_error_line(self) -> None:
        self.editor.text = SOURCE
        self.editor.show_error_line(1)
        self.editor.text = "x = 1"
        self.assertEqual(self.editor.text_widget.tag_ranges("error_line"), ())

    def test_read_only_ignores_typing(self) -> None:
        self.editor.text = SOURCE
        self.editor.set_read_only(True)
        self.editor.text_widget.insert("1.0", "typed ")
        self.assertEqual(self.editor.text, SOURCE)
        self.editor.set_read_only(False)
        self.editor.text_widget.insert("1.0", "# ")
        self.assertTrue(self.editor.text.startswith("# def"))

    def test_text_can_be_set_while_read_only(self) -> None:
        self.editor.set_read_only(True)
        self.editor.text = SOURCE
        self.assertEqual(self.editor.text, SOURCE)

    def test_tab_inserts_four_spaces(self) -> None:
        self.editor.text = "x"
        self.editor.text_widget.mark_set("insert", "1.0")
        self.editor.insert_indent()
        self.assertEqual(self.editor.text, "    x")
        self.assertTrue(self.editor.text_widget.bind("<Tab>"))

    def test_enter_keeps_the_indentation(self) -> None:
        self.editor.text = "def go():\n    x = 1"
        self.editor.text_widget.mark_set("insert", "end-1c")
        self.editor.new_line_with_indent()
        self.assertEqual(self.editor.text, "def go():\n    x = 1\n    ")
        self.assertTrue(self.editor.text_widget.bind("<Return>"))

    def test_modified_flag(self) -> None:
        self.editor.text = SOURCE
        self.assertFalse(self.editor.modified)
        self.editor.text_widget.insert("end", "\n")
        self.assertTrue(self.editor.modified)
        self.editor.mark_saved()
        self.assertFalse(self.editor.modified)

    def test_removed_editors_are_collected_on_the_main_thread(self) -> None:
        # Left to the cyclic collector, a removed editor's fonts would be
        # deleted on whatever thread happens to collect them, and Tk calls
        # from other threads wait up to a second each.
        root = hidden_root(self)
        removed = weakref.ref(CodeEditor(root))
        remove_widgets(root)
        self.assertIsNone(removed())

    def test_changes_are_reported(self) -> None:
        self.editor.text = "x = 1"
        self.editor.text_widget.insert("end", "2")
        self.editor.refresh_now()
        self.assertGreater(self.changes, 0)


if __name__ == "__main__":
    unittest.main()
