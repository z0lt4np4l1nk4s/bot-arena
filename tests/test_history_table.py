"""Tests for the rows, sorting and filters of the history tables."""

import unittest
from dataclasses import replace
from datetime import datetime

from arena.gui.history_table import (
    bot_names,
    duel_row,
    filter_summaries,
    record_match_ids,
    short_date,
    solo_row,
    sort_summaries,
    winner_tag,
    within_period,
)
from arena.model.side import Side
from arena.model.state import ModeKind
from arena.storage.records import MatchSummary, SoloRecord

NOW = datetime(2026, 11, 28, 23, 0)
DUEL = MatchSummary(
    match_id=1,
    played_at=datetime(2026, 11, 11, 14, 5, 30),
    mode=ModeKind.DUEL,
    seed=9,
    bots={Side.BLUE: "Hard", Side.RED: "Medium"},
    winner=Side.BLUE,
    delivered={Side.BLUE: 8, Side.RED: 7},
    turns=170,
    solo_turns_used=None,
)
SOLO = MatchSummary(
    match_id=2,
    played_at=datetime(2026, 11, 10, 9, 0),
    mode=ModeKind.SOLO,
    seed=10,
    bots={Side.BLUE: "my_bot"},
    winner=None,
    delivered={Side.BLUE: 8},
    turns=104,
    solo_turns_used=104,
)
LATER = replace(
    DUEL,
    match_id=3,
    played_at=datetime(2026, 12, 1, 8, 0),
    seed=100,
    bots={Side.BLUE: "Easy", Side.RED: "my_bot"},
    turns=200,
)
ALL = [DUEL, SOLO, LATER]


def ids(summaries: list[MatchSummary]) -> list[int | None]:
    return [summary.match_id for summary in summaries]


class RowTest(unittest.TestCase):
    def test_short_date_this_year_and_other_year(self) -> None:
        self.assertEqual(short_date(DUEL.played_at, NOW), "11.11. 14:05")
        self.assertEqual(
            short_date(datetime(2025, 3, 2, 7, 9), NOW), "02.03.2025 07:09"
        )

    def test_duel_row(self) -> None:
        self.assertEqual(
            duel_row(DUEL, NOW),
            (
                "11.11. 14:05",
                "Hard",
                "Medium",
                "Blue wins 8:7",
                "170",
                "9",
                "▶",
                "✕",
            ),
        )

    def test_solo_row_finished_and_not(self) -> None:
        self.assertEqual(
            solo_row(SOLO, True, 8, NOW),
            ("10.11. 09:00", "my_bot", "104", "10", "★ record", "▶", "✕"),
        )
        unfinished = replace(
            SOLO, solo_turns_used=None, delivered={Side.BLUE: 5}, turns=300
        )
        self.assertEqual(
            solo_row(unfinished, False, 8, NOW),
            (
                "10.11. 09:00",
                "my_bot",
                "did not finish, 5 / 8",
                "10",
                "",
                "▶",
                "✕",
            ),
        )

    def test_within_period(self) -> None:
        now = datetime(2026, 11, 28, 12, 0)
        cases = [
            (datetime(2020, 1, 1), "Any time", True),
            (datetime(2026, 11, 28, 0, 1), "Today", True),
            (datetime(2026, 11, 27, 23, 59), "Today", False),
            (datetime(2026, 11, 21, 12, 0), "Last 7 days", True),
            (datetime(2026, 11, 21, 11, 59), "Last 7 days", False),
            (datetime(2026, 10, 29, 12, 0), "Last 30 days", True),
            (datetime(2026, 10, 29, 11, 0), "Last 30 days", False),
        ]
        for played_at, period, expected in cases:
            with self.subTest(period=period, played_at=played_at):
                self.assertIs(within_period(played_at, period, now), expected)

    def test_unknown_period_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            within_period(NOW, "Last year", NOW)

    def test_winner_tag(self) -> None:
        self.assertEqual(winner_tag(DUEL), "blue")
        self.assertEqual(winner_tag(replace(DUEL, winner=Side.RED)), "red")
        self.assertEqual(winner_tag(replace(DUEL, winner=None)), "draw")


class RecordTest(unittest.TestCase):
    def test_record_match_ids_marks_earliest_matching_run(self) -> None:
        later_same = replace(
            SOLO, match_id=5, played_at=datetime(2026, 11, 12, 9, 0)
        )
        slower = replace(SOLO, match_id=6, solo_turns_used=120, turns=120)
        other_bot = replace(SOLO, match_id=7, bots={Side.BLUE: "Hard"})
        record = SoloRecord(10, 104, "my_bot", datetime(2026, 11, 12, 9, 0))
        self.assertEqual(
            record_match_ids(
                [later_same, slower, other_bot, SOLO, DUEL], [record]
            ),
            {2},
        )

    def test_only_one_run_holds_the_record(self) -> None:
        twin = replace(SOLO, match_id=8, played_at=datetime(2026, 11, 9))
        record = SoloRecord(10, 104, "my_bot", datetime(2026, 11, 10, 9, 0))
        self.assertEqual(record_match_ids([SOLO, twin], [record]), {8})

    def test_no_records_marks_nothing(self) -> None:
        self.assertEqual(record_match_ids(ALL, []), set())


class SortTest(unittest.TestCase):
    def test_sort_by_seed_is_numeric(self) -> None:
        self.assertEqual(ids(sort_summaries(ALL, "seed", False)), [1, 2, 3])

    def test_sort_by_turns_is_numeric(self) -> None:
        self.assertEqual(ids(sort_summaries(ALL, "turns", False)), [2, 1, 3])

    def test_sort_by_date_is_chronological(self) -> None:
        self.assertEqual(ids(sort_summaries(ALL, "date", False)), [2, 1, 3])

    def test_sort_by_text_column(self) -> None:
        self.assertEqual(ids(sort_summaries(ALL, "blue", False)), [3, 1, 2])

    def test_sort_by_bot_uses_blue(self) -> None:
        self.assertEqual(ids(sort_summaries(ALL, "bot", False)), [3, 1, 2])

    def test_descending_reverses(self) -> None:
        self.assertEqual(ids(sort_summaries(ALL, "seed", True)), [3, 2, 1])

    def test_unknown_column_is_an_error(self) -> None:
        with self.assertRaises(KeyError):
            sort_summaries(ALL, "colour", False)


class FilterTest(unittest.TestCase):
    def test_filter_by_mode_and_bot(self) -> None:
        self.assertEqual(
            ids(filter_summaries(ALL, ModeKind.DUEL, None)), [1, 3]
        )
        # A bot matches on either side.
        self.assertEqual(ids(filter_summaries(ALL, None, "my_bot")), [2, 3])
        self.assertEqual(
            ids(filter_summaries(ALL, ModeKind.DUEL, "my_bot")), [3]
        )
        self.assertEqual(ids(filter_summaries(ALL, None, None)), [1, 2, 3])

    def test_bot_names_are_unique_and_sorted(self) -> None:
        self.assertEqual(bot_names(ALL), ["Easy", "Hard", "Medium", "my_bot"])


if __name__ == "__main__":
    unittest.main()
