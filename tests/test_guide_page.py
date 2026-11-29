"""Tests for the Guide page: showing the guide and searching it."""

import unittest

from arena.gui.guide_page import GuidePage
from gui_support import hidden_root, run_binding


class GuidePageTest(unittest.TestCase):
    def setUp(self) -> None:
        self.page = GuidePage(hidden_root(self))

    def test_search_shows_a_placeholder_until_typing(self) -> None:
        placeholder = self.page.placeholder_label
        self.assertEqual(placeholder.cget("text"), "Search the guide")
        self.assertNotEqual(placeholder.winfo_manager(), "")
        self.page.search_entry.insert(0, "shot")
        self.assertEqual(placeholder.winfo_manager(), "")
        self.page.search_entry.delete(0, "end")
        self.assertNotEqual(placeholder.winfo_manager(), "")

    def tagged(self, tag: str) -> str:
        ranges = self.page.text.tag_ranges(tag)
        return " ".join(
            self.page.text.get(start, end)
            for start, end in zip(ranges[0::2], ranges[1::2], strict=True)
        )

    def test_page_shows_headings_and_code(self) -> None:
        self.assertIn("Your first bot", self.tagged("heading"))
        self.assertIn("def decide", self.tagged("code"))

    def test_text_is_read_only(self) -> None:
        self.assertEqual(str(self.page.text.cget("state")), "disabled")

    def test_search_counts_and_marks_matches(self) -> None:
        count = self.page.search("carrying_golden")
        self.assertGreaterEqual(count, 2)
        self.assertEqual(len(self.page.text.tag_ranges("match")), 2 * count)

    def test_search_ignores_case(self) -> None:
        self.assertGreater(self.page.search("BOTSTATE"), 0)

    def test_empty_search_clears_marks(self) -> None:
        self.page.search("turn")
        self.assertEqual(self.page.search(""), 0)
        self.assertEqual(self.page.text.tag_ranges("match"), ())

    def test_return_in_the_field_searches(self) -> None:
        self.page.search_entry.insert(0, "next_step")
        run_binding(self.page.search_entry, "<Return>")
        self.assertNotEqual(self.page.text.tag_ranges("match"), ())


if __name__ == "__main__":
    unittest.main()
