"""Tests for the clickable action columns at the end of table rows."""

import unittest
from tkinter import ttk

from arena.gui.table_actions import RowActions
from gui_support import hidden_root


class RowActionsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = hidden_root(self)
        self.table = ttk.Treeview(
            self.root, columns=["name", "open", "delete"], show="headings"
        )
        self.table.pack()
        self.first = self.table.insert("", "end", values=("a", "▶", "✕"))
        self.second = self.table.insert("", "end", values=("b", "▶", "✕"))
        self.opened: list[str] = []
        self.actions = RowActions(
            self.table,
            {
                "open": ("Open it", self.opened.append),
                "delete": ("Delete it", lambda _item: None),
            },
        )

    def test_hover_runs_after_the_tables_own_handling(self) -> None:
        # The Treeview class resets the cursor on Motion; ours comes later.
        tags = list(self.table.bindtags())
        ours = [tag for tag in tags if tag.startswith("RowActions")]
        self.assertEqual(len(ours), 1)
        self.assertEqual(tags.index(ours[0]), tags.index("Treeview") + 1)

    def test_hover_lights_up_one_row_at_a_time(self) -> None:
        self.actions.hover(self.first, "name")
        self.actions.hover(self.second, "name")
        self.assertEqual(self.table.tag_has("hover"), (self.second,))

    def test_hand_and_tooltip_only_over_an_action(self) -> None:
        self.actions.hover(self.first, "open")
        self.assertEqual(str(self.table.cget("cursor")), "hand2")
        self.assertEqual(self.actions.tip.text, "Open it")
        self.actions.hover(self.first, "name")
        self.assertEqual(str(self.table.cget("cursor")), "")

    def test_leaving_the_rows_clears_the_hover(self) -> None:
        self.actions.hover(self.first, "open")
        self.actions.hover("", "")
        self.assertEqual(self.table.tag_has("hover"), ())

    def test_act_runs_the_action_of_a_row(self) -> None:
        self.actions.act(self.second, "open")
        self.assertEqual(self.opened, [self.second])

    def test_act_ignores_other_columns_and_no_row(self) -> None:
        self.actions.act(self.first, "name")
        self.actions.act("", "open")
        self.assertEqual(self.opened, [])

    def test_columns_are_plain_strings(self) -> None:
        columns = self.actions.columns
        self.assertEqual(columns, ["name", "open", "delete"])
        self.assertTrue(all(type(name) is str for name in columns))


if __name__ == "__main__":
    unittest.main()
