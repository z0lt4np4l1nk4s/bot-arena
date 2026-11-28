"""Tests for the Series tab: settings, progress, results and history."""

import unittest
from concurrent.futures import Executor, ThreadPoolExecutor

from applications import wait_for
from arena.bots.source import BotSource
from arena.gui.series_tab import SeriesTab
from arena.rules import Rules
from arena.runtime.series import SeriesRun, series_jobs
from arena.storage.repository import InMemoryMatchRepository
from gui_support import hidden_root

TINY = Rules(duel_max_turns=10)
BUILTINS = [BotSource.builtin(name) for name in ("Easy", "Hard", "Medium")]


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

    def test_defaults(self) -> None:
        self.assertEqual(self.tab.first_combo.get(), "Hard (built-in)")
        self.assertEqual(self.tab.second_combo.get(), "Medium (built-in)")
        self.assertEqual(self.tab.matches_spinbox.get(), "20")

    def test_start_runs_and_shows_results(self) -> None:
        self.set_matches("10")
        self.tab.start_button.invoke()
        self.assertTrue(self.tab.start_button.instate(["disabled"]))
        self.assertTrue(self.run_to_the_end())
        rows = self.tab.results_table.get_children()
        self.assertEqual(len(rows), 2)
        bots = [self.tab.results_table.set(row, "bot") for row in rows]
        self.assertEqual(bots, ["Hard", "Medium"])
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

    def test_same_bot_on_both_sides_is_allowed(self) -> None:
        self.tab.second_combo.set("Hard (built-in)")
        self.set_matches("10")
        self.tab.start_button.invoke()
        self.assertTrue(self.run_to_the_end())
        bots = [
            self.tab.results_table.set(row, "bot")
            for row in self.tab.results_table.get_children()
        ]
        self.assertEqual(bots, ["Hard", "Hard (second)"])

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
