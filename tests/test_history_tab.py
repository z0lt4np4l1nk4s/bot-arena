"""Tests for the History page: Duel and Solo views, open and delete."""

import dataclasses
import unittest
from datetime import date, datetime, timedelta
from unittest import mock

from arena.gui.history_tab import HistoryTab
from arena.gui.widgets import PAGE_HIDDEN
from arena.model.side import Side
from arena.model.state import ModeKind
from arena.storage.records import MatchSummary, RecordedMatch, SoloRecord
from arena.storage.repository import InMemoryMatchRepository
from gui_support import hidden_root
from recorded import record_match

RECORDED = record_match(turns=10)
# The recorded matches were played on this day.
NOW = datetime(2026, 11, 11, 18, 0)


def variant(seed: int, **changes: object) -> RecordedMatch:
    """The recorded match with another seed, time and summary fields."""
    summary = dataclasses.replace(
        RECORDED.summary,
        seed=seed,
        played_at=RECORDED.summary.played_at + timedelta(minutes=seed),
        **changes,  # type: ignore[arg-type]
    )
    return dataclasses.replace(RECORDED, summary=summary)


def solo(seed: int, bot: str, turns_used: int | None) -> RecordedMatch:
    """A solo run of ``bot`` on ``seed``."""
    return variant(
        seed,
        mode=ModeKind.SOLO,
        bots={Side.BLUE: bot},
        winner=None,
        delivered={Side.BLUE: 8 if turns_used else 5},
        solo_turns_used=turns_used,
    )


class HistoryTabTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = hidden_root(self)
        self.repository = InMemoryMatchRepository()
        self.repository.save_match(variant(9, winner=Side.RED))
        self.repository.save_match(variant(10, winner=None))
        self.repository.save_match(solo(11, "Medium", 10))
        self.repository.save_match(solo(12, "Easy", None))
        self.repository.save_solo_record(
            SoloRecord(11, 10, "Medium", datetime(2026, 11, 11, 12, 0))
        )
        self.opened: list[RecordedMatch] = []
        self.deleted: list[int] = []
        self.tab = self.make_tab()

    def make_tab(self) -> HistoryTab:
        return HistoryTab(
            self.root,
            self.repository,
            self.opened.append,
            self.deleted.append,
            clock=lambda: NOW,
        )

    def rows(self) -> tuple[str, ...]:
        return tuple(self.tab.table.get_children())

    def column(self, name: str) -> list[str]:
        return [self.tab.table.set(row, name) for row in self.rows()]

    def test_duel_view_lists_duels_newest_first(self) -> None:
        self.assertEqual(self.tab.mode_switch.selected, "Duel")
        self.assertIs(self.tab.table, self.tab.duel_table)
        self.assertEqual(self.column("seed"), ["10", "9"])

    def test_header_click_sorts_and_second_click_reverses(self) -> None:
        self.tab.sort_by("seed")
        self.assertEqual(self.column("seed"), ["9", "10"])
        self.tab.sort_by("seed")
        self.assertEqual(self.column("seed"), ["10", "9"])

    def test_duel_rows_coloured_by_winner(self) -> None:
        tags = [self.tab.table.item(row, "tags") for row in self.rows()]
        self.assertEqual([list(tag) for tag in tags], [["draw"], ["red"]])

    def test_switch_shows_solo_view(self) -> None:
        self.tab.mode_switch.select("Solo")
        self.assertIs(self.tab.table, self.tab.solo_table)
        self.assertEqual(self.tab.duel_table.master.winfo_manager(), "")
        self.assertEqual(self.column("seed"), ["12", "11"])
        self.assertEqual(self.column("record"), ["", "★ record"])
        self.assertEqual(self.column("turns"), ["did not finish, 5 / 9", "10"])

    def test_bot_filter_lists_every_bot(self) -> None:
        values = list(self.tab.bot_combo.cget("values"))
        self.assertEqual(values, ["All bots", "Easy", "Medium", "Hard"])

    def test_bot_filter_limits_rows(self) -> None:
        self.tab.mode_switch.select("Solo")
        self.tab.bot_combo.set("Easy")
        self.tab.refresh()
        self.assertEqual(self.column("seed"), ["12"])

    def test_filter_falls_back_when_bot_disappears(self) -> None:
        self.tab.bot_combo.set("Easy")
        for summary in self.repository.list_matches():
            if summary.bots[Side.BLUE] == "Easy" and summary.match_id:
                self.repository.delete_match(summary.match_id)
        self.tab.refresh()
        self.assertEqual(self.tab.bot_combo.get(), "All bots")

    def test_double_click_opens_match(self) -> None:
        self.tab.table.selection_set(self.rows()[0])
        self.tab.open_selected()
        self.assertEqual(len(self.opened), 1)
        self.assertEqual(self.opened[0].summary.seed, 10)

    def test_hovered_row_lights_up(self) -> None:
        first, second = self.rows()
        self.tab.hover(first, "seed")
        self.assertIn("hover", self.tab.table.item(first, "tags"))
        self.tab.hover(second, "seed")
        self.assertNotIn("hover", self.tab.table.item(first, "tags"))
        self.assertIn("hover", self.tab.table.item(second, "tags"))
        self.tab.hover("", "")
        self.assertNotIn("hover", self.tab.table.item(second, "tags"))

    def test_actions_have_tooltips(self) -> None:
        row = self.rows()[0]
        tip = self.tab.row_actions.tip
        self.tab.hover(row, "open")
        self.assertEqual(tip.text, "Open in the viewer")
        self.tab.hover(row, "delete")
        self.assertEqual(tip.text, "Delete this match")
        self.tab.hover(row, "seed")
        self.assertFalse(tip.shown)

    def test_hover_runs_after_the_tables_own_handling(self) -> None:
        tags = list(self.tab.duel_table.bindtags())
        ours = [tag for tag in tags if tag.startswith("RowActions")]
        self.assertEqual(len(ours), 1)
        self.assertGreater(tags.index(ours[0]), tags.index("Treeview"))

    def test_action_columns_are_plain_names(self) -> None:
        # Tk hands back column names as its own objects; compared with
        # "delete" they never matched, so the actions ignored the mouse.
        columns = self.tab.row_actions.columns
        self.assertIn("delete", columns)
        self.assertTrue(all(type(name) is str for name in columns))

    def test_hand_cursor_over_the_actions(self) -> None:
        row = self.rows()[0]
        self.tab.hover(row, "delete")
        self.assertEqual(str(self.tab.table.cget("cursor")), "hand2")
        self.tab.hover(row, "seed")
        self.assertEqual(str(self.tab.table.cget("cursor")), "")

    def test_rows_end_with_action_symbols(self) -> None:
        row = self.rows()[0]
        self.assertEqual(self.tab.table.set(row, "open"), "▶")
        self.assertEqual(self.tab.table.set(row, "delete"), "✕")

    def test_play_again_cell_plays_that_row_again(self) -> None:
        again: list[MatchSummary] = []
        self.tab.on_play_again = again.append
        row = self.rows()[1]
        self.assertEqual(self.tab.table.set(row, "again"), "↻")
        self.tab.act_on_cell(row, "again")
        self.assertEqual([summary.seed for summary in again], [9])

    def test_open_cell_opens_that_row(self) -> None:
        self.tab.act_on_cell(self.rows()[1], "open")
        self.assertEqual(self.opened[0].summary.seed, 9)

    def test_other_cells_do_nothing(self) -> None:
        self.tab.act_on_cell(self.rows()[1], "seed")
        self.assertEqual(self.opened, [])

    def test_open_and_delete_work_in_solo_view(self) -> None:
        self.tab.mode_switch.select("Solo")
        self.tab.act_on_cell(self.rows()[0], "open")
        self.assertEqual(self.opened[0].summary.seed, 12)
        with mock.patch("arena.gui.history_tab.ask_yes_no", return_value=True):
            self.tab.act_on_cell(self.rows()[0], "delete")
        self.assertEqual(self.column("seed"), ["11"])
        self.assertEqual(len(self.deleted), 1)

    def test_delete_cell_asks_and_deletes_that_row(self) -> None:
        with mock.patch("arena.gui.history_tab.ask_yes_no", return_value=True):
            self.tab.act_on_cell(self.rows()[1], "delete")
        self.assertEqual(self.column("seed"), ["10"])
        self.assertEqual(len(self.repository.list_matches()), 3)
        self.assertEqual(self.deleted, [1])

    def test_declined_delete_keeps_the_match(self) -> None:
        with mock.patch(
            "arena.gui.history_tab.ask_yes_no", return_value=False
        ):
            self.tab.act_on_cell(self.rows()[1], "delete")
        self.assertEqual(len(self.repository.list_matches()), 4)
        self.assertEqual(self.deleted, [])

    def test_leaving_the_page_closes_the_calendar(self) -> None:
        popup = self.tab.date_field.open_calendar()
        self.tab.event_generate(PAGE_HIDDEN)
        self.assertFalse(popup.winfo_exists())

    def test_filters_sit_next_to_the_switch(self) -> None:
        for widget in (
            self.tab.bot_combo,
            self.tab.date_field,
        ):
            with self.subTest(widget=widget):
                self.assertEqual(widget.pack_info()["side"], "left")

    def test_date_filter_limits_rows(self) -> None:
        old = variant(8)
        old = dataclasses.replace(
            old,
            summary=dataclasses.replace(
                old.summary, played_at=datetime(2026, 11, 1, 9, 0)
            ),
        )
        self.repository.save_match(old)
        self.tab.refresh()
        self.assertEqual(self.column("seed"), ["10", "9", "8"])
        # One day only: the matches played on it.
        self.tab.date_field.set_value(date(2026, 11, 1))
        self.assertEqual(self.column("seed"), ["8"])
        self.tab.date_field.set_value(date(2026, 11, 5))
        self.assertEqual(self.column("seed"), [])
        self.tab.date_field.set_value(None)
        self.assertEqual(self.column("seed"), ["10", "9", "8"])

    def test_no_open_or_delete_buttons_above_the_table(self) -> None:
        self.assertFalse(hasattr(self.tab, "open_button"))
        self.assertFalse(hasattr(self.tab, "delete_button"))

    def test_open_without_selection_does_nothing(self) -> None:
        self.tab.open_selected()
        self.assertEqual(self.opened, [])

    def test_empty_history_in_both_views(self) -> None:
        self.repository = InMemoryMatchRepository()
        self.tab = self.make_tab()
        self.assertEqual(self.rows(), ())
        self.tab.mode_switch.select("Solo")
        self.assertEqual(self.rows(), ())
        self.assertEqual(list(self.tab.bot_combo.cget("values")), ["All bots"])


if __name__ == "__main__":
    unittest.main()
