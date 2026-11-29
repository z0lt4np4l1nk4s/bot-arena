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

    def test_selection_is_above_token_colours(self) -> None:
        names = list(self.editor.text_widget.tag_names())
        for tag in ("keyword", "type", "string", "error_line"):
            with self.subTest(tag=tag):
                self.assertLess(names.index(tag), names.index("sel"))

    def test_lines_have_extra_spacing(self) -> None:
        for widget in (self.editor.text_widget, self.editor.line_numbers):
            with self.subTest(widget=str(widget)):
                self.assertEqual(int(widget.cget("spacing1")), 3)
                self.assertEqual(int(widget.cget("spacing3")), 3)

    def test_line_marks_show_in_gutter(self) -> None:
        self.editor.text = SOURCE
        self.editor.set_line_marks({2: "error", 4: "warning"})
        numbers = self.numbers()
        self.assertTrue(numbers[1].startswith("●"))
        self.assertTrue(numbers[3].startswith("●"))
        self.assertEqual(numbers[0].strip(), "1")
        self.editor.set_line_marks({})
        self.assertEqual(self.numbers()[1].strip(), "2")

    def test_ruler_sits_at_column_79(self) -> None:
        self.editor.update_idletasks()
        zero = self.editor.text_font.measure("0")
        padding = int(self.editor.text_widget.cget("padx"))
        self.assertEqual(
            int(self.editor.ruler.place_info()["x"]), padding + 79 * zero
        )

    def test_cursor_line_is_highlighted(self) -> None:
        self.editor.text = SOURCE
        self.editor.go_to_line(4)
        ranges = self.editor.text_widget.tag_ranges("current_line")
        self.assertEqual(str(ranges[0]), "4.0")

    def test_cursor_blinks_and_is_visible(self) -> None:
        widget = self.editor.text_widget
        self.assertGreaterEqual(int(widget.cget("insertwidth")), 2)
        self.assertGreater(int(widget.cget("insertofftime")), 0)

    def test_go_to_line_moves_the_cursor(self) -> None:
        self.editor.text = SOURCE
        self.editor.go_to_line(4)
        self.assertEqual(self.editor.text_widget.index("insert"), "4.0")

    def test_status_line_counts_warnings(self) -> None:
        self.editor.text = "x = 1  \ny = 2  \n"
        self.assertEqual(len(self.editor.warnings), 2)
        self.assertEqual(
            self.editor.style_label.cget("text"),
            "2 style warnings · line 1: whitespace at the end of the line",
        )
        self.editor.text = "x = 1\n"
        self.assertEqual(self.editor.style_label.cget("text"), "")

    def test_status_line_takes_no_room_without_warnings(self) -> None:
        self.editor.text = "x = 1\n"
        self.assertEqual(self.editor.style_label.winfo_manager(), "")
        self.editor.text = "x = 1  \n"
        self.assertNotEqual(self.editor.style_label.winfo_manager(), "")

    def test_one_warning_is_singular(self) -> None:
        self.editor.text = "x = 1  \n"
        self.assertTrue(
            str(self.editor.style_label.cget("text")).startswith(
                "1 style warning ·"
            )
        )

    def test_next_warning_moves_and_wraps(self) -> None:
        self.editor.text = "x = 1  \ny = 2\nz = 3  \n"
        self.editor.next_warning()
        self.assertEqual(self.editor.text_widget.index("insert"), "3.0")
        self.editor.next_warning()
        self.assertEqual(self.editor.text_widget.index("insert"), "1.0")

    def test_warning_marks_in_gutter(self) -> None:
        self.editor.text = "x = 1\ny = 2  \n"
        self.assertTrue(self.numbers()[1].startswith("●"))
        self.assertEqual(self.numbers()[0].strip(), "1")

    def test_error_line_mark_wins_over_warning(self) -> None:
        self.editor.text = "x = 1  \n"
        self.editor.show_error_line(1)
        tags = self.editor.line_numbers.tag_names("1.0")
        self.assertIn("error", tags)

    def test_tidy_is_undone_in_one_step(self) -> None:
        original = "if x:  \n\ty = 1\n"
        self.editor.text = original
        self.assertIsNone(self.editor.tidy())
        self.assertEqual(self.editor.text, "if x:\n    y = 1\n")
        self.editor.text_widget.edit_undo()
        self.assertEqual(self.editor.text, original)

    def test_tidy_clears_the_error_mark(self) -> None:
        self.editor.text = "x = 1  \n"
        self.editor.show_error_line(1)
        self.editor.tidy()
        self.assertNotIn("error", self.editor.line_numbers.tag_names("1.0"))

    def test_tidy_reports_unreadable_code(self) -> None:
        self.editor.text = 'x = """open\n'
        self.assertIn("syntax", str(self.editor.tidy()))
        self.assertEqual(self.editor.text, 'x = """open\n')

    def test_text_round_trip(self) -> None:
        self.editor.text = SOURCE
        self.assertEqual(self.editor.text, SOURCE)

    def test_line_numbers_follow_the_text(self) -> None:
        # With the final newline, so no style mark sits in the gutter.
        self.editor.text = SOURCE + "\n"
        self.assertEqual(self.numbers(), ["1", "2", "3", "4", "5", "6"])
        self.editor.text_widget.insert("end", "y = 3\n")
        self.editor.refresh_now()
        self.assertEqual(self.numbers()[-1], "7")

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
