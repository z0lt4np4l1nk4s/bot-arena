"""Tests for finding the parts of Python code to colour."""

import unittest

from arena.gui.syntax import Span, highlight_spans


def tagged(source: str) -> list[tuple[str, str]]:
    """Each span as (tag, the text it covers) for one-line sources."""
    return [
        (span.tag, _text_of(source, span)) for span in highlight_spans(source)
    ]


def _text_of(source: str, span: Span) -> str:
    """The text a span covers in a one-line source."""
    start, end = span.start[1], span.end[1]
    return source[start:end]


def tags_of(source: str) -> dict[str, str]:
    """Each coloured piece of one-line ``source`` and its tag."""
    pieces = {}
    for span in highlight_spans(source):
        first, last = span.start[1], span.end[1]
        pieces[source[first:last]] = span.tag
    return pieces


class TypeTagTest(unittest.TestCase):
    def test_class_names_are_types(self) -> None:
        self.assertEqual(tags_of("x: BotState")["BotState"], "type")

    def test_builtin_types_are_types(self) -> None:
        tags = tags_of("y: tuple[int, str] = list()")
        for name in ("tuple", "int", "str", "list"):
            with self.subTest(name=name):
                self.assertEqual(tags[name], "type")

    def test_other_builtins_stay_builtins(self) -> None:
        self.assertEqual(tags_of("print(len(x))")["len"], "builtin")

    def test_all_caps_is_not_a_type(self) -> None:
        self.assertNotIn("LIMIT", tags_of("LIMIT = 3"))

    def test_attribute_after_dot_is_not_a_type(self) -> None:
        self.assertNotIn("Thing", tags_of("x = state.Thing"))

    def test_class_definition_name_stays_definition(self) -> None:
        self.assertEqual(tags_of("class MyBot:")["MyBot"], "definition")


class HighlightSpansTest(unittest.TestCase):
    def test_keywords_and_builtins(self) -> None:
        self.assertEqual(
            highlight_spans("if len(x): pass"),
            [
                Span("keyword", (1, 0), (1, 2)),
                Span("builtin", (1, 3), (1, 6)),
                Span("keyword", (1, 11), (1, 15)),
            ],
        )

    def test_strings_comments_and_numbers(self) -> None:
        self.assertEqual(
            tagged("x = 'hi' + 42  # note"),
            [("string", "'hi'"), ("number", "42"), ("comment", "# note")],
        )

    def test_triple_quoted_string_spans_lines(self) -> None:
        spans = highlight_spans('text = """one\ntwo"""\n')
        self.assertEqual(spans, [Span("string", (1, 7), (2, 6))])

    def test_definition_names(self) -> None:
        self.assertEqual(
            tagged("class MyBot: pass"),
            [
                ("keyword", "class"),
                ("definition", "MyBot"),
                ("keyword", "pass"),
            ],
        )
        self.assertIn(("definition", "go"), tagged("def go(): return 1"))

    def test_true_false_none_are_keywords(self) -> None:
        self.assertEqual(
            [tag for tag, _ in tagged("a = (True, False, None)")],
            ["keyword", "keyword", "keyword"],
        )

    def test_plain_names_are_not_marked(self) -> None:
        self.assertEqual(highlight_spans("state = me + opponent"), [])

    def test_unterminated_string_highlights_up_to_it(self) -> None:
        spans = highlight_spans('if x:\n    y = "open\n')
        self.assertEqual(spans[0], Span("keyword", (1, 0), (1, 2)))

    def test_open_bracket_does_not_raise(self) -> None:
        spans = highlight_spans("print(1,\n")
        self.assertEqual(spans[0].tag, "builtin")

    def test_bad_indentation_does_not_raise(self) -> None:
        source = "def f():\n        return 1\n    return 2\n"
        self.assertIn(
            "keyword", [span.tag for span in highlight_spans(source)]
        )

    def test_stray_tab_and_odd_characters_do_not_raise(self) -> None:
        highlight_spans("x = 1\n\tif x: $ ? `\n")

    def test_attributes_are_not_builtins(self) -> None:
        self.assertEqual(highlight_spans("size = state.map.size + x.len"), [])

    def test_empty_text(self) -> None:
        self.assertEqual(highlight_spans(""), [])


if __name__ == "__main__":
    unittest.main()
