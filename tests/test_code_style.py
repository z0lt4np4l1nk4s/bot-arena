"""Tests for the style warnings and Tidy of the code editor."""

import unittest

from arena.bots.library import TEMPLATE_NAMES, template_source
from arena.gui.code_style import StyleWarning, style_warnings, tidy

LONG = "x = " + "1" * 80 + "\n"


def messages(source: str) -> list[tuple[int, str]]:
    return [(w.line, w.message) for w in style_warnings(source)]


class StyleWarningTest(unittest.TestCase):
    def test_long_line(self) -> None:
        self.assertEqual(
            messages(LONG), [(1, "line is longer than 79 characters")]
        )

    def test_line_of_79_is_fine(self) -> None:
        self.assertEqual(messages("x = " + "1" * 75 + "\n"), [])

    def test_tab_in_indentation(self) -> None:
        source = "if x:\n\ty = 1\n"
        self.assertEqual(messages(source), [(2, "tab in the indentation")])

    def test_trailing_whitespace(self) -> None:
        self.assertEqual(
            messages("x = 1   \n"), [(1, "whitespace at the end of the line")]
        )

    def test_two_blank_lines_before_top_level_def(self) -> None:
        source = "import os\n\ndef go():\n    pass\n"
        self.assertEqual(
            messages(source),
            [(3, "expected 2 blank lines before a top-level definition")],
        )
        fine = "import os\n\n\ndef go():\n    pass\n"
        self.assertEqual(messages(fine), [])

    def test_first_definition_needs_no_blank_lines(self) -> None:
        self.assertEqual(messages("class A:\n    pass\n"), [])

    def test_decorated_def_is_checked_at_the_decorator(self) -> None:
        source = "x = 1\n\n\n@decorate\ndef go():\n    pass\n"
        self.assertEqual(messages(source), [])
        crowded = "x = 1\n@decorate\ndef go():\n    pass\n"
        self.assertEqual(
            messages(crowded),
            [(2, "expected 2 blank lines before a top-level definition")],
        )

    def test_comment_above_def_is_skipped(self) -> None:
        source = "x = 1\n\n\n# The main bot.\nclass A:\n    pass\n"
        self.assertEqual(messages(source), [])

    def test_missing_final_newline(self) -> None:
        self.assertEqual(
            messages("x = 1\ny = 2"),
            [(2, "no newline at the end of the file")],
        )
        self.assertEqual(messages(""), [])

    def test_whitespace_inside_a_string_is_not_a_warning(self) -> None:
        source = 'text = """one  \n\ttwo\n"""\n'
        self.assertEqual(messages(source), [])

    def test_clean_code_has_no_warnings(self) -> None:
        for template in TEMPLATE_NAMES:
            with self.subTest(template=template):
                self.assertEqual(
                    style_warnings(template_source(template, "my_bot")), []
                )

    def test_warnings_are_sorted_by_line(self) -> None:
        source = "x = 1  \n" + LONG
        lines = [warning.line for warning in style_warnings(source)]
        self.assertEqual(lines, sorted(lines))
        self.assertIsInstance(style_warnings(source)[0], StyleWarning)


class TidyTest(unittest.TestCase):
    def test_tidy_fixes_whitespace_tabs_and_final_newline(self) -> None:
        source = "if x:  \n\ty = 1\t\n\n\n"
        self.assertEqual(tidy(source), "if x:\n    y = 1\n")

    def test_tidy_adds_the_final_newline(self) -> None:
        self.assertEqual(tidy("x = 1"), "x = 1\n")
        self.assertEqual(tidy(""), "")

    def test_tidy_keeps_whitespace_inside_strings(self) -> None:
        source = 'text = """one  \n\ttwo  \n"""   \n'
        self.assertEqual(tidy(source), 'text = """one  \n\ttwo  \n"""\n')

    def test_tidy_refuses_untokenizable_code(self) -> None:
        with self.assertRaises(ValueError):
            tidy('text = """never closed\n')

    def test_tidy_keeps_mixed_indentation_valid(self) -> None:
        # Spaces before a tab: a tab reaches the next multiple of 8, so
        # turning it into 4 spaces would break the code.
        source = "if x:\n      \tif y:\n         pass\n"
        compile(source, "bot", "exec")
        compile(tidy(source), "bot", "exec")

    def test_tidy_twice_changes_nothing(self) -> None:
        once = tidy("if x:  \n\ty = 1\n")
        self.assertEqual(tidy(once), once)


if __name__ == "__main__":
    unittest.main()
