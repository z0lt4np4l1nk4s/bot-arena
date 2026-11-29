"""Tests for the editor's searchable list of bots."""

import unittest

from arena.gui.bot_list import BotEntry, BotList, matching_bots
from arena.gui.theme import MIDNIGHT
from gui_support import click, hidden_root, run_binding

ENTRIES = [
    BotEntry("Easy", True),
    BotEntry("Hard", True),
    BotEntry("my_runner", False),
    BotEntry("Sniper", False),
]


class MatchingTest(unittest.TestCase):
    def test_matching_ignores_case_and_spaces(self) -> None:
        names = [entry.name for entry in matching_bots(ENTRIES, "  RUN ")]
        self.assertEqual(names, ["my_runner"])

    def test_empty_query_matches_all(self) -> None:
        self.assertEqual(matching_bots(ENTRIES, ""), ENTRIES)


class BotListTest(unittest.TestCase):
    def setUp(self) -> None:
        self.calls: list[tuple[str, str]] = []
        self.list = BotList(
            hidden_root(self),
            lambda entry: self.calls.append(("open", entry.name)),
            lambda name: self.calls.append(("copy", name)),
            lambda name: self.calls.append(("rename", name)),
            lambda name: self.calls.append(("delete", name)),
        )
        self.list.set_bots(ENTRIES)

    def search(self, text: str) -> None:
        self.list.search_entry.delete(0, "end")
        self.list.search_entry.insert(0, text)

    def test_rows_show_builtins_first_with_tag(self) -> None:
        self.assertEqual(self.list.shown, ENTRIES)
        easy = self.list.rows[ENTRIES[0]]
        self.assertEqual(easy.tag_label.cget("text"), "built-in")
        runner = self.list.rows[ENTRIES[2]]
        self.assertEqual(runner.tag_label.winfo_manager(), "")

    def test_builtin_rows_offer_copy_user_rows_rename_and_delete(self) -> None:
        self.assertEqual(set(self.list.rows[ENTRIES[0]].buttons), {"copy"})
        self.assertEqual(
            set(self.list.rows[ENTRIES[2]].buttons), {"rename", "delete"}
        )

    def test_icons_are_packed_before_the_name(self) -> None:
        # Packed first, the icons keep their room when a long name does
        # not fit; the name is what gets cut.
        row = self.list.rows[ENTRIES[2]]
        slaves = row.inner.pack_slaves()
        self.assertEqual(slaves[-1], row.name_label)
        self.assertNotIn(row.name_label, slaves[: len(row.buttons)])

    def test_click_opens(self) -> None:
        click(self.list.rows[ENTRIES[3]])
        self.assertEqual(self.calls, [("open", "Sniper")])

    def test_icon_buttons_call_back_with_the_name(self) -> None:
        self.list.rows[ENTRIES[1]].buttons["copy"].invoke()
        self.list.rows[ENTRIES[2]].buttons["rename"].invoke()
        self.list.rows[ENTRIES[3]].buttons["delete"].invoke()
        self.assertEqual(
            self.calls,
            [("copy", "Hard"), ("rename", "my_runner"), ("delete", "Sniper")],
        )

    def test_search_hides_rows_and_shows_empty_message(self) -> None:
        self.search("sni")
        self.assertEqual(self.list.shown, [ENTRIES[3]])
        self.assertEqual(self.list.rows[ENTRIES[0]].winfo_manager(), "")
        self.assertEqual(self.list.empty_label.winfo_manager(), "")
        self.search("nobody")
        self.assertEqual(self.list.shown, [])
        self.assertNotEqual(self.list.empty_label.winfo_manager(), "")
        self.assertEqual(self.list.empty_label.cget("text"), "No bot matches")

    def test_search_shows_a_placeholder_until_typing(self) -> None:
        placeholder = self.list.placeholder_label
        self.assertEqual(placeholder.cget("text"), "Search bots")
        self.assertNotEqual(placeholder.winfo_manager(), "")
        self.search("sn")
        self.assertEqual(placeholder.winfo_manager(), "")
        self.search("")
        self.assertNotEqual(placeholder.winfo_manager(), "")

    def test_search_field_stands_out_from_the_page(self) -> None:
        self.assertEqual(self.list.search_field.fill, MIDNIGHT.surface)

    def test_row_icons_have_tooltips(self) -> None:
        button = self.list.rows[ENTRIES[2]].buttons["rename"]
        self.assertEqual(button.tip.text, "Rename my_runner")

    def test_escape_clears_the_search(self) -> None:
        self.search("sni")
        run_binding(self.list.search_entry, "<Escape>")
        self.assertEqual(self.list.search_entry.get(), "")
        self.assertEqual(self.list.shown, ENTRIES)

    def test_selected_row_is_highlighted(self) -> None:
        self.list.select(ENTRIES[2])
        self.assertEqual(
            self.list.rows[ENTRIES[2]].fill, MIDNIGHT.accent_background
        )
        self.assertEqual(self.list.rows[ENTRIES[3]].fill, MIDNIGHT.surface)
        self.list.select(None)
        self.assertEqual(self.list.rows[ENTRIES[2]].fill, MIDNIGHT.surface)

    def test_new_bots_keep_the_selection(self) -> None:
        self.list.select(ENTRIES[3])
        self.list.set_bots([*ENTRIES, BotEntry("zeta", False)])
        self.assertEqual(
            self.list.rows[ENTRIES[3]].fill, MIDNIGHT.accent_background
        )


if __name__ == "__main__":
    unittest.main()
