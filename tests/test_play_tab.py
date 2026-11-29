"""Tests for the Play page: choosing the mode, bots and seed."""

import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from arena.bots.source import BotSource
from arena.gui.play_tab import PlayTab, parse_seed
from arena.model.side import Side
from arena.model.state import ModeKind
from arena.storage.records import MatchSummary, SoloRecord
from gui_support import hidden_root

BUILTINS = [BotSource.builtin(name) for name in ("Easy", "Hard", "Medium")]
StartCall = tuple[ModeKind, BotSource, BotSource | None, int]
RECORD = SoloRecord(5, 166, "Hard", datetime(2026, 11, 28, 22, 48))


class ParseSeedTest(unittest.TestCase):
    def test_seed_accepts_numbers_with_spaces(self) -> None:
        self.assertEqual(parse_seed(" 42 "), 42)
        self.assertEqual(parse_seed("0"), 0)
        self.assertEqual(parse_seed(str(2**63 - 1)), 2**63 - 1)

    def test_seed_rejects_text_negative_and_too_large(self) -> None:
        for text in ("", "abc", "4.5", "-1", "²", str(2**63)):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_seed(text)


def summary(mode: ModeKind, bots: dict[Side, str], seed: int) -> MatchSummary:
    """A saved match of ``bots`` on ``seed``; the rest does not matter."""
    return MatchSummary(
        None,
        datetime(2026, 11, 29, 12, 0),
        mode,
        seed,
        bots,
        None,
        dict.fromkeys(bots, 0),
        10,
        None,
    )


class PlayAgainTest(unittest.TestCase):
    def setUp(self) -> None:
        self.starts: list[StartCall] = []
        self.tab = PlayTab(
            hidden_root(self),
            lambda: list(BUILTINS),
            lambda *call: self.starts.append(call),
            lambda: None,
            lambda _seed: None,
        )

    def test_duel_starts_with_the_same_bots_and_seed(self) -> None:
        bots = {Side.BLUE: "Medium", Side.RED: "Easy"}
        self.tab.play_again(summary(ModeKind.DUEL, bots, 77))
        mode, blue, red, seed = self.starts[0]
        self.assertEqual((mode, seed), (ModeKind.DUEL, 77))
        self.assertEqual(blue.name, "Medium")
        self.assertEqual(red.name if red else None, "Easy")
        self.assertEqual(self.tab.seed_entry.get(), "77")

    def test_solo_starts_a_solo_run(self) -> None:
        self.tab.play_again(summary(ModeKind.SOLO, {Side.BLUE: "Hard"}, 5))
        mode, blue, red, seed = self.starts[0]
        self.assertEqual(
            (mode, blue.name, red, seed), (ModeKind.SOLO, "Hard", None, 5)
        )
        self.assertEqual(self.tab.mode, ModeKind.SOLO)

    def test_nothing_changes_while_a_match_runs(self) -> None:
        self.tab.set_running(True)
        before = self.tab.seed_entry.get()
        bots = {Side.BLUE: "Medium", Side.RED: "Easy"}
        self.tab.play_again(summary(ModeKind.DUEL, bots, 77))
        self.assertEqual(self.starts, [])
        self.assertEqual(self.tab.seed_entry.get(), before)
        self.assertIn("already running", self.tab.message_label.cget("text"))

    def test_a_deleted_bot_cannot_play_again(self) -> None:
        bots = {Side.BLUE: "gone", Side.RED: "Easy"}
        self.tab.play_again(summary(ModeKind.DUEL, bots, 3))
        self.assertEqual(self.starts, [])
        self.assertIn("gone", self.tab.message_label.cget("text"))


class PlayTabTest(unittest.TestCase):
    def setUp(self) -> None:
        self.bots = list(BUILTINS)
        self.starts: list[StartCall] = []
        self.stops = 0
        self.records = {RECORD.seed: RECORD}
        self.tab = PlayTab(
            hidden_root(self),
            lambda: list(self.bots),
            self.record_start,
            self.record_stop,
            self.solo_record,
        )

    def record_start(
        self,
        mode: ModeKind,
        blue: BotSource,
        red: BotSource | None,
        seed: int,
    ) -> None:
        self.starts.append((mode, blue, red, seed))

    def record_stop(self) -> None:
        self.stops += 1

    def solo_record(self, seed: int) -> SoloRecord | None:
        return self.records.get(seed)

    def set_seed(self, text: str) -> None:
        self.tab.seed_entry.delete(0, "end")
        self.tab.seed_entry.insert(0, text)

    def test_seed_field_takes_only_digits(self) -> None:
        self.set_seed("")
        self.tab.seed_entry.insert(0, "12a-3.4")
        self.assertEqual(self.tab.seed_entry.get(), "")
        self.tab.seed_entry.insert(0, "1234")
        self.assertEqual(self.tab.seed_entry.get(), "1234")

    def test_seed_row_controls_have_one_height(self) -> None:
        self.tab.update_idletasks()
        heights = {
            self.tab.seed_entry.winfo_reqheight(),
            self.tab.random_button.winfo_reqheight(),
        }
        self.assertEqual(len(heights), 1, heights)

    def test_defaults_are_medium_against_easy(self) -> None:
        self.assertEqual(self.tab.blue_combo.get(), "Medium (built-in)")
        self.assertEqual(self.tab.red_combo.get(), "Easy (built-in)")
        self.assertEqual(self.tab.mode_switch.selected, "Duel")

    def test_start_calls_back_with_choices(self) -> None:
        self.tab.blue_combo.set("Hard (built-in)")
        self.set_seed("42")
        self.tab.start_button.invoke()
        self.assertEqual(
            self.starts,
            [
                (
                    ModeKind.DUEL,
                    BotSource.builtin("Hard"),
                    BotSource.builtin("Easy"),
                    42,
                )
            ],
        )

    def test_solo_shows_one_bot_card(self) -> None:
        self.tab.mode_switch.select("Solo")
        self.assertEqual(self.tab.duel_cards.winfo_manager(), "")
        self.assertNotEqual(self.tab.solo_card.winfo_manager(), "")
        self.assertIs(self.tab.mode, ModeKind.SOLO)

    def test_solo_start_passes_no_red_bot(self) -> None:
        self.tab.mode_switch.select("Solo")
        self.tab.solo_combo.set("Hard (built-in)")
        self.tab.start_button.invoke()
        mode, blue, red, _ = self.starts[0]
        self.assertEqual(
            (mode, blue, red), (ModeKind.SOLO, BotSource.builtin("Hard"), None)
        )

    def test_mode_switch_keeps_choices(self) -> None:
        self.tab.blue_combo.set("Hard (built-in)")
        self.tab.mode_switch.select("Solo")
        self.assertEqual(self.tab.solo_combo.get(), "Hard (built-in)")
        self.tab.solo_combo.set("Medium (built-in)")
        self.tab.mode_switch.select("Duel")
        self.assertEqual(self.tab.blue_combo.get(), "Medium (built-in)")
        self.assertEqual(self.tab.red_combo.get(), "Easy (built-in)")

    def test_start_text_follows_mode(self) -> None:
        self.assertEqual(self.tab.start_button.text, "Start match")
        self.tab.mode_switch.select("Solo")
        self.assertEqual(self.tab.start_button.text, "Start run")

    def test_record_line_shows_the_seed_record(self) -> None:
        self.set_seed("5")
        self.assertEqual(
            self.tab.record_label.cget("text"),
            "Best on this seed: 166 turns (Hard).",
        )
        for text in ("6", "abc"):
            with self.subTest(seed=text):
                self.set_seed(text)
                self.assertEqual(self.tab.record_label.cget("text"), "")

    def test_record_line_updates_when_the_page_is_refreshed(self) -> None:
        self.set_seed("6")
        self.assertEqual(self.tab.record_label.cget("text"), "")
        self.records[6] = SoloRecord(6, 90, "Easy", RECORD.played_at)
        self.tab.refresh_bots()
        self.assertEqual(
            self.tab.record_label.cget("text"),
            "Best on this seed: 90 turns (Easy).",
        )

    def test_invalid_seed_shows_error_and_does_not_start(self) -> None:
        self.set_seed("abc")
        self.tab.start_button.invoke()
        self.assertEqual(self.starts, [])
        self.assertNotEqual(self.tab.message_label.cget("text"), "")

    def test_random_button_fills_a_seed(self) -> None:
        self.tab.seed_entry.delete(0, "end")
        self.tab.random_button.invoke()
        self.assertLess(parse_seed(self.tab.seed_entry.get()), 1_000_000)

    def test_running_disables_start(self) -> None:
        self.tab.set_running(True)
        self.assertTrue(self.tab.start_button.instate(["disabled"]))
        self.tab.stop_button.invoke()
        self.assertEqual(self.stops, 1)
        self.tab.set_running(False)
        self.assertFalse(self.tab.start_button.instate(["disabled"]))

    def test_stop_is_shown_only_while_running(self) -> None:
        self.assertEqual(self.tab.stop_button.winfo_manager(), "")
        self.tab.set_running(True)
        self.assertNotEqual(self.tab.stop_button.winfo_manager(), "")
        self.tab.set_running(False)
        self.assertEqual(self.tab.stop_button.winfo_manager(), "")

    def test_switching_mode_while_running_keeps_start_disabled(self) -> None:
        self.tab.set_running(True)
        self.tab.mode_switch.select("Solo")
        self.tab.mode_switch.select("Duel")
        self.assertTrue(self.tab.start_button.instate(["disabled"]))

    def test_broken_bot_is_marked_and_cannot_start(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "broken.py"
        path.write_text("class A:\n    def decide(self\n", encoding="utf-8")
        self.bots.append(BotSource.from_file(path))
        self.tab.refresh_bots()
        self.assertIn(
            "broken (has an error)", self.tab.blue_combo.cget("values")
        )
        self.tab.blue_combo.set("broken (has an error)")
        self.tab.start_button.invoke()
        self.assertEqual(self.starts, [])
        self.assertIn(
            "Fix it in the Editor", str(self.tab.message_label.cget("text"))
        )

    def test_new_user_bot_appears_after_refresh(self) -> None:
        self.bots.append(BotSource.from_file(Path("user_bots/my_bot.py")))
        self.tab.refresh_bots()
        self.assertIn("my_bot", self.tab.blue_combo.cget("values"))
        self.assertIn("my_bot", self.tab.solo_combo.cget("values"))
        self.assertEqual(self.tab.blue_combo.get(), "Medium (built-in)")

    def test_removed_bot_falls_back_to_default(self) -> None:
        self.bots.append(BotSource.from_file(Path("user_bots/my_bot.py")))
        self.tab.refresh_bots()
        self.tab.blue_combo.set("my_bot")
        self.tab.solo_combo.set("my_bot")
        self.bots.pop()
        self.tab.refresh_bots()
        self.assertEqual(self.tab.blue_combo.get(), "Medium (built-in)")
        self.assertEqual(self.tab.solo_combo.get(), "Medium (built-in)")


if __name__ == "__main__":
    unittest.main()
