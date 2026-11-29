"""Tests for the Series tab: settings, progress, results and history."""

import dataclasses
import tempfile
import unittest
from concurrent.futures import Executor, ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from unittest import mock

from applications import wait_for
from arena.bots.source import BotSource
from arena.gui.series_tab import SeriesTab
from arena.gui.theme import MIDNIGHT
from arena.rules import Rules
from arena.runtime.series import SeriesRun, series_jobs
from arena.storage.records import BotSummary, SeriesSummary
from arena.storage.repository import InMemoryMatchRepository
from gui_support import hidden_root

TINY = Rules(duel_max_turns=10)
BUILTINS = [BotSource.builtin(name) for name in ("Easy", "Hard", "Medium")]
SUMMARY = SeriesSummary(
    None,
    datetime(2026, 11, 28, 22, 55),
    12,
    77,
    BotSummary("Hard", 9, 1, 2, 7.4, 3.1, 0, 0),
    BotSummary("Medium", 1, 9, 2, 4.1, 0.4, 0, 0),
    stopped=False,
)


def thread_pool(workers: int) -> Executor:
    """A thread pool instead of processes: fast enough for tests."""
    return ThreadPoolExecutor(workers)


class SeriesTabTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = hidden_root(self)
        self.repository = InMemoryMatchRepository()
        self.created: list[tuple[str, str, int, int]] = []
        self.tab = SeriesTab(
            self.root, lambda: list(BUILTINS), self.create, self.repository
        )
        self.addCleanup(self.tab.stop)

    def create(
        self, first: BotSource, second: BotSource, matches: int, seed: int
    ) -> SeriesRun:
        self.created.append((first.name, second.name, matches, seed))
        jobs = series_jobs(first, second, matches, seed, TINY)
        return SeriesRun(jobs, workers=2, executor_factory=thread_pool)

    def set_matches(self, text: str) -> None:
        self.tab.matches_spinbox.delete(0, "end")
        self.tab.matches_spinbox.insert(0, text)

    def run_to_the_end(self) -> bool:
        def step() -> None:
            self.tab.poll()
            self.root.update()

        return wait_for(lambda: not self.tab.is_running, 30, step)

    def message(self) -> str:
        return str(self.tab.message_label.cget("text"))

    def card_names(self) -> list[str]:
        return [
            str(card.name_label.cget("text")) for card in self.tab.result_cards
        ]

    def test_cards_show_both_bots_after_a_run(self) -> None:
        self.set_matches("10")
        self.tab.start_button.invoke()
        self.assertTrue(self.run_to_the_end())
        for card in self.tab.result_cards:
            with self.subTest(card=card.name_label.cget("text")):
                self.assertIn("delivered", str(card.detail_label.cget("text")))
        self.assertRegex(
            str(self.tab.score_label.cget("text")), r"^\d+ : \d+$"
        )

    def test_score_sits_between_the_bot_cards(self) -> None:
        # Like the viewer: first bot left (blue), wins in the middle,
        # second bot right (red).
        self.tab.show_saved(SUMMARY)
        self.assertEqual(self.tab.score_label.cget("text"), "9 : 1")
        self.assertEqual(self.tab.score_caption.cget("text"), "wins")
        first, second = self.tab.result_cards
        self.assertEqual(first.grid_info()["column"], 0)
        middle = self.tab.score_label.winfo_parent()
        self.assertEqual(
            self.root.nametowidget(middle).grid_info()["column"], 1
        )
        self.assertEqual(second.grid_info()["column"], 2)
        self.assertEqual(first.stripe_colour, MIDNIGHT.blue)
        self.assertEqual(second.stripe_colour, MIDNIGHT.red)

    def test_random_button_stands_out_from_its_card(self) -> None:
        self.assertNotEqual(self.tab.random_button.fill, MIDNIGHT.surface)

    def test_broken_bot_cannot_run_a_series(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "broken.py"
        path.write_text("x = (\n", encoding="utf-8")
        self.tab._sources["broken (has an error)"] = BotSource.from_file(path)
        self.tab.first_combo.set("broken (has an error)")
        self.set_matches("10")
        self.tab.start_button.invoke()
        self.assertEqual(self.created, [])
        self.assertIn("Fix it in the Editor", self.message())

    def test_seed_field_takes_only_digits(self) -> None:
        self.tab.seed_entry.delete(0, "end")
        self.tab.seed_entry.insert(0, "x9")
        self.assertEqual(self.tab.seed_entry.get(), "")
        self.tab.seed_entry.insert(0, "99")
        self.assertEqual(self.tab.seed_entry.get(), "99")

    def test_seed_card_is_not_taller_than_the_others(self) -> None:
        self.root.update_idletasks()
        heights = [card.winfo_reqheight() for card in self.tab.settings_cards]
        self.assertEqual(len(set(heights)), 1, heights)

    def test_history_headings_line_up_with_their_values(self) -> None:
        # A centred heading over left-aligned values made the Result
        # column look empty.
        for column in self.tab.history_table["columns"]:
            with self.subTest(column=column):
                self.assertEqual(
                    str(self.tab.history_table.heading(column, "anchor")), "w"
                )

    def test_history_heading_says_series_history(self) -> None:
        self.assertEqual(
            self.tab.history_heading.cget("text"), "Series history"
        )

    def test_history_shows_start_seed(self) -> None:
        self.repository.save_series(SUMMARY)
        self.tab.refresh_history()
        row = self.tab.history_table.get_children()[0]
        self.assertEqual(self.tab.history_table.set(row, "seed"), "77")
        self.assertEqual(
            self.tab.history_table.set(row, "result"), "9 : 1, 2 draws"
        )

    def saved_row(self) -> str:
        self.repository.save_series(SUMMARY)
        self.tab.refresh_history()
        return str(self.tab.history_table.get_children()[0])

    def test_history_rows_end_with_rerun_and_delete(self) -> None:
        row = self.saved_row()
        self.assertEqual(self.tab.history_table.set(row, "rerun"), "↻")
        self.assertEqual(self.tab.history_table.set(row, "delete"), "✕")

    def test_delete_asks_and_removes_the_series(self) -> None:
        row = self.saved_row()
        with mock.patch("arena.gui.series_tab.ask_yes_no", return_value=False):
            self.tab.row_actions.act(row, "delete")
        self.assertEqual(len(self.repository.list_series()), 1)
        with mock.patch("arena.gui.series_tab.ask_yes_no", return_value=True):
            self.tab.row_actions.act(row, "delete")
        self.assertEqual(self.repository.list_series(), [])
        self.assertEqual(self.tab.history_table.get_children(), ())

    def test_rerun_plays_the_same_series_again(self) -> None:
        row = self.saved_row()
        self.tab.row_actions.act(row, "rerun")
        self.assertEqual(self.created, [("Hard", "Medium", 12, 77)])
        self.assertTrue(self.run_to_the_end())

    def test_rerun_waits_until_the_running_series_ends(self) -> None:
        self.set_matches("10")
        self.tab.start_button.invoke()
        seed = self.tab.seed_entry.get()
        self.tab.row_actions.act(self.saved_row(), "rerun")
        self.assertEqual(len(self.created), 1)
        self.assertEqual(self.tab.seed_entry.get(), seed)
        self.assertIn("already running", self.message())

    def test_rerun_of_a_bot_that_is_gone_says_so(self) -> None:
        gone = dataclasses.replace(
            SUMMARY, first=dataclasses.replace(SUMMARY.first, name="ghost")
        )
        self.repository.save_series(gone)
        self.tab.refresh_history()
        row = str(self.tab.history_table.get_children()[0])
        self.tab.row_actions.act(row, "rerun")
        self.assertEqual(self.created, [])
        self.assertIn("ghost", self.message())

    def test_selecting_history_row_shows_its_result(self) -> None:
        self.repository.save_series(SUMMARY)
        self.tab.refresh_history()
        row = self.tab.history_table.get_children()[0]
        self.tab.history_table.selection_set(row)
        self.root.update()
        self.assertEqual(self.card_names(), ["Hard", "Medium"])
        self.assertEqual(self.tab.score_label.cget("text"), "9 : 1")

    def test_run_button_sits_in_the_progress_row(self) -> None:
        # The settings row has no room left for it in a narrow window.
        self.assertIs(self.tab.start_button.master, self.tab.progress.master)

    def test_stop_is_shown_only_while_running(self) -> None:
        self.assertEqual(self.tab.stop_button.winfo_manager(), "")
        self.set_matches("10")
        self.tab.start_button.invoke()
        self.assertNotEqual(self.tab.stop_button.winfo_manager(), "")
        self.assertTrue(self.run_to_the_end())
        self.assertEqual(self.tab.stop_button.winfo_manager(), "")

    def test_defaults(self) -> None:
        self.assertEqual(self.tab.first_combo.get(), "Hard (built-in)")
        self.assertEqual(self.tab.second_combo.get(), "Medium (built-in)")
        self.assertEqual(self.tab.matches_spinbox.get(), "20")

    def test_start_runs_and_shows_results(self) -> None:
        self.set_matches("10")
        self.tab.start_button.invoke()
        self.assertTrue(self.tab.start_button.instate(["disabled"]))
        self.assertTrue(self.run_to_the_end())
        self.assertEqual(self.card_names(), ["Hard", "Medium"])
        self.assertFalse(self.tab.start_button.instate(["disabled"]))

    def test_progress_counts_finished_matches(self) -> None:
        self.set_matches("10")
        self.tab.start_button.invoke()
        self.run_to_the_end()
        self.assertEqual(
            str(self.tab.progress_label.cget("text")), "10 / 10 matches"
        )
        self.assertEqual(float(self.tab.progress.cget("value")), 10.0)

    def test_odd_count_is_rejected_with_a_message(self) -> None:
        for text in ("21", "8", "202", "many"):
            with self.subTest(text=text):
                self.set_matches(text)
                self.tab.start_button.invoke()
                self.assertEqual(self.created, [])
                self.assertIn("even number from 10 to 200", self.message())

    def test_empty_page_shows_a_note_instead_of_blank_cards(self) -> None:
        self.assertNotEqual(self.tab.empty_note.winfo_manager(), "")
        self.assertEqual(self.tab.result_row.winfo_manager(), "")

    def test_a_shown_series_replaces_the_note(self) -> None:
        self.set_matches("10")
        self.tab.start_button.invoke()
        self.assertEqual(self.tab.empty_note.winfo_manager(), "")
        self.assertNotEqual(self.tab.result_row.winfo_manager(), "")

    def test_same_bot_on_both_sides_is_allowed(self) -> None:
        self.tab.second_combo.set("Hard (built-in)")
        self.set_matches("10")
        self.tab.start_button.invoke()
        self.assertTrue(self.run_to_the_end())
        self.assertEqual(self.card_names(), ["Hard", "Hard"])

    def test_finished_series_is_saved_and_listed(self) -> None:
        self.set_matches("10")
        self.tab.start_button.invoke()
        self.run_to_the_end()
        saved = self.repository.list_series()
        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0].matches, 10)
        self.assertEqual(len(self.tab.history_table.get_children()), 1)

    def test_series_with_failed_matches_is_not_saved(self) -> None:
        self.tab._sources["Nobody"] = BotSource.builtin("Nobody")
        self.tab.first_combo.set("Nobody")
        self.set_matches("10")
        self.tab.start_button.invoke()
        self.assertTrue(self.run_to_the_end())
        self.assertEqual(self.repository.list_series(), [])
        self.assertIn("not saved", self.message())
        self.assertIn("10 matches failed", self.message())

    def test_stop_from_the_tab_saves_nothing(self) -> None:
        self.set_matches("200")
        self.tab.start_button.invoke()
        self.tab.stop_button.invoke()
        self.assertTrue(self.run_to_the_end())
        self.assertEqual(self.repository.list_series(), [])
        self.assertIn("stopped", self.message())


if __name__ == "__main__":
    unittest.main()
