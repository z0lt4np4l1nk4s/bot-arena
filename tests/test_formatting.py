"""Tests for the texts and lines the match viewer shows."""

import unittest
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from arena.bots.source import BotSource
from arena.gui.formatting import (
    LogRow,
    bot_label,
    bot_result_detail,
    centre_score,
    delivered_text,
    describe_action,
    log_message,
    log_rows,
    match_info,
    player_status,
    result_text,
    score_text,
    series_result_text,
    shot_lines,
    solo_record_text,
)
from arena.model.actions import Action
from arena.model.geometry import Direction, Position
from arena.model.replies import BotReply
from arena.model.side import Side
from arena.model.state import Event, EventKind, ModeKind
from arena.rules import Rules
from arena.storage.records import (
    BotSummary,
    MatchSummary,
    SeriesSummary,
    SoloRecord,
    TurnRecord,
)
from builders import make_state, with_crystals, with_player

RULES = Rules(grid_size=10)
EMPTY = "." * 10
DUEL = make_state(
    [".B..R.....", *[EMPTY] * 9], rules=RULES
)  # Blue at (1, 0), Red at (4, 0)


def summary(**changes: object) -> MatchSummary:
    """A finished duel summary with some fields changed."""
    base = MatchSummary(
        match_id=1,
        played_at=datetime(2026, 11, 11, 14, 5),
        mode=ModeKind.DUEL,
        seed=3,
        bots={Side.BLUE: "Hard", Side.RED: "Medium"},
        winner=Side.BLUE,
        delivered={Side.BLUE: 9, Side.RED: 7},
        turns=170,
        solo_turns_used=None,
    )
    # Field names and values vary per test, so they cannot be typed here.
    return replace(base, **changes)  # type: ignore[arg-type]


class DescribeActionTest(unittest.TestCase):
    def test_every_kind_of_action(self) -> None:
        cases = [
            (Action.move(Direction.RIGHT), "move right"),
            (Action.shoot(Direction.UP), "shoot up"),
            (Action.trap(Position(4, 5)), "trap at (4, 5)"),
            (Action.wait(), "wait"),
        ]
        for action, text in cases:
            with self.subTest(text=text):
                self.assertEqual(describe_action(action), text)


class LogRowsTest(unittest.TestCase):
    def test_log_rows_carry_the_action_kind(self) -> None:
        record = TurnRecord(
            3,
            DUEL,
            {
                Side.BLUE: BotReply(3, Action.shoot(Direction.UP), 1.0),
                Side.RED: BotReply(3, Action.trap(Position(4, 5)), 1.0),
            },
        )
        kinds = [row.kind for row in log_rows(record)]
        self.assertEqual(kinds, ["shoot", "trap"])

    def test_one_row_per_side_blue_first(self) -> None:
        record = TurnRecord(
            5,
            DUEL,
            {
                Side.RED: BotReply(5, Action.wait(), 3.0),
                Side.BLUE: BotReply(
                    5, Action.move(Direction.LEFT, "home"), 12.345
                ),
            },
        )
        self.assertEqual(
            log_rows(record),
            [
                LogRow(5, Side.BLUE, "move left", "home", "12.3", "", "move"),
                LogRow(5, Side.RED, "wait", "", "3.0", "", "wait"),
            ],
        )

    def test_log_rows_show_timeout_and_error(self) -> None:
        record = TurnRecord(
            2,
            DUEL,
            {
                Side.BLUE: BotReply(2, Action.wait(), 100.0, timed_out=True),
                Side.RED: BotReply(2, Action.wait(), 0.0, error="boom"),
            },
        )
        problems = [row.problem for row in log_rows(record)]
        self.assertEqual(problems, ["timed out", "boom"])


class PlayerStatusTest(unittest.TestCase):
    def test_ready_bot(self) -> None:
        state = with_player(DUEL, Side.BLUE, carrying=2)
        self.assertEqual(
            player_status(state.player(Side.BLUE), RULES),
            "carrying 2/3 · shot ready · traps 3",
        )

    def test_status_shows_golden(self) -> None:
        state = with_player(DUEL, Side.BLUE, carrying_golden=True)
        self.assertEqual(
            player_status(state.player(Side.BLUE), RULES),
            "carrying 0/3 + golden · shot ready · traps 3",
        )

    def test_cooling_down_and_disabled(self) -> None:
        state = with_player(
            DUEL,
            Side.RED,
            shoot_cooldown=4,
            stunned_turns=2,
            trapped_turns=3,
            free_traps=1,
        )
        self.assertEqual(
            player_status(state.player(Side.RED), RULES),
            "carrying 0/3 · shot in 4 · traps 1 · stunned 2 · trapped 3",
        )


class ScoreTextTest(unittest.TestCase):
    def test_duel_score_shows_progress(self) -> None:
        state = with_player(DUEL, Side.BLUE, delivered=3, carrying=1)
        state = with_crystals(state, {Position(5, 5): 4})
        state = with_player(state, Side.RED, delivered=5)
        state = with_crystals(state, {Position(6, 6): 3}, Side.RED)
        self.assertEqual(score_text(state), "Blue 3/8 : 5/8 Red")

    def test_golden_round_is_mentioned(self) -> None:
        state = with_player(DUEL, Side.BLUE, delivered=8)
        state = with_player(state, Side.RED, delivered=8)
        state = replace(state, golden=Position(5, 5))
        self.assertEqual(
            score_text(state), "Blue 8/8 : 8/8 Red · golden crystal"
        )

    def test_solo_score_counts_all_crystals(self) -> None:
        solo = make_state(["B.2.......", *[EMPTY] * 9], rules=RULES)
        solo = with_player(solo, Side.BLUE, delivered=3, carrying=1)
        # 3 delivered + 1 carried + 2 on the ground.
        self.assertEqual(score_text(solo), "Delivered 3 of 6")


class BotLabelTest(unittest.TestCase):
    def test_builtin_and_user_bots(self) -> None:
        self.assertEqual(
            bot_label(BotSource.builtin("Hard")), "Hard (built-in)"
        )
        self.assertEqual(
            bot_label(BotSource.from_file(Path("user_bots/my_bot.py"))),
            "my_bot",
        )


class ScoreboardTextTest(unittest.TestCase):
    def test_centre_score(self) -> None:
        state = with_player(DUEL, Side.BLUE, delivered=6)
        state = with_player(state, Side.RED, delivered=5)
        self.assertEqual(centre_score(state), "6 : 5")

    def test_centre_score_is_empty_in_solo(self) -> None:
        self.assertEqual(centre_score(replace(DUEL, mode=ModeKind.SOLO)), "")

    def test_delivered_text(self) -> None:
        state = with_crystals(DUEL, {Position(5, 5): 2}, Side.BLUE)
        state = with_player(state, Side.BLUE, delivered=6)
        self.assertEqual(delivered_text(state, Side.BLUE), "6 / 8")

    def test_match_info_mentions_golden(self) -> None:
        self.assertEqual(
            match_info(ModeKind.DUEL, 972464, DUEL), "Duel · seed 972464"
        )
        golden = replace(
            DUEL, crystals={Side.BLUE: {}, Side.RED: {}}, golden=Position(5, 5)
        )
        self.assertEqual(
            match_info(ModeKind.DUEL, 3, golden),
            "Duel · seed 3 · golden crystal in play",
        )

    def test_log_message_prefers_problem(self) -> None:
        row = LogRow(2, Side.RED, "wait", "thinking", "12.0", "boom")
        self.assertEqual(log_message(row), "boom")
        self.assertEqual(log_message(replace(row, problem="")), "thinking")


HARD = BotSummary("Hard", 9, 1, 2, 7.44, 3.06, 0, 1)
MEDIUM = BotSummary("Medium", 1, 9, 2, 4.1, 0.4, 1, 0)


def series(first: BotSummary, second: BotSummary) -> SeriesSummary:
    return SeriesSummary(
        None, datetime(2026, 1, 1), 12, 5, first, second, False
    )


class SeriesTextTest(unittest.TestCase):
    def test_bot_result_detail(self) -> None:
        self.assertEqual(
            bot_result_detail(HARD),
            "2 draws · 1 loss · 75% wins · 7.4 delivered · 3.1 ms"
            " · 0 errors · 1 timeout",
        )
        self.assertEqual(
            bot_result_detail(MEDIUM),
            "2 draws · 9 losses · 8% wins · 4.1 delivered · 0.4 ms"
            " · 1 error · 0 timeouts",
        )

    def test_series_result_text(self) -> None:
        self.assertEqual(
            series_result_text(series(HARD, MEDIUM)), "9 : 1, 2 draws"
        )
        one_draw = replace(HARD, draws=1)
        self.assertEqual(
            series_result_text(series(one_draw, MEDIUM)), "9 : 1, 1 draw"
        )


class SoloRecordTextTest(unittest.TestCase):
    def test_solo_record_text(self) -> None:
        record = SoloRecord(5, 166, "Hard", datetime(2026, 11, 28))
        self.assertEqual(
            solo_record_text(record), "Best on this seed: 166 turns (Hard)."
        )
        self.assertEqual(solo_record_text(None), "")


class ResultTextTest(unittest.TestCase):
    def test_duel_results(self) -> None:
        cases = [
            (summary(), "Blue wins 9:7"),
            (
                summary(
                    winner=Side.RED, delivered={Side.BLUE: 2, Side.RED: 5}
                ),
                "Red wins 2:5",
            ),
            (
                summary(winner=None, delivered={Side.BLUE: 8, Side.RED: 8}),
                "Draw 8:8",
            ),
        ]
        for value, text in cases:
            with self.subTest(text=text):
                self.assertEqual(result_text(value), text)

    def test_solo_results(self) -> None:
        finished = summary(
            mode=ModeKind.SOLO,
            bots={Side.BLUE: "Medium"},
            winner=None,
            delivered={Side.BLUE: 8},
            solo_turns_used=104,
        )
        unfinished = replace(
            finished, delivered={Side.BLUE: 5}, solo_turns_used=None
        )
        self.assertEqual(result_text(finished), "Finished in 104 turns")
        self.assertEqual(result_text(unfinished), "Not finished (5 delivered)")


class ShotLinesTest(unittest.TestCase):
    def test_shot_lines_from_shooter_to_end(self) -> None:
        shot = Event(EventKind.SHOT, Side.BLUE, Position(4, 0))
        state = replace(DUEL, events=(shot,))
        self.assertEqual(
            shot_lines(state),
            [(Side.BLUE, [Position(2, 0), Position(3, 0), Position(4, 0)])],
        )

    def test_shot_into_adjacent_wall_has_no_line(self) -> None:
        shot = Event(EventKind.SHOT, Side.RED, Position(4, 0))
        state = replace(DUEL, events=(shot,))
        self.assertEqual(shot_lines(state), [(Side.RED, [])])

    def test_turn_without_shots(self) -> None:
        self.assertEqual(shot_lines(DUEL), [])


if __name__ == "__main__":
    unittest.main()
