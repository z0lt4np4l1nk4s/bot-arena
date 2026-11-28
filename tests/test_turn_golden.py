"""Tests for the golden crystal: when it appears and how it is won."""

import unittest

from arena.engine.turn import resolve_turn
from arena.map_generator.generator import golden_cell
from arena.model.actions import Action
from arena.model.geometry import Direction, Position
from arena.model.side import Side
from arena.model.state import EventKind, GameState
from arena.rules import Rules
from builders import make_state, with_player

RULES = Rules(grid_size=6)
EMPTY = "......"
UP, DOWN = Direction.UP, Direction.DOWN
LEFT, RIGHT = Direction.LEFT, Direction.RIGHT


def play(
    state: GameState,
    blue: Action | None = None,
    red: Action | None = None,
) -> GameState:
    """Resolve one turn with the given actions (``None`` means wait)."""
    actions = {}
    if blue is not None:
        actions[Side.BLUE] = blue
    if red is not None:
        actions[Side.RED] = red
    return resolve_turn(state, actions, RULES)


def both_one_step_from_home() -> GameState:
    """Each bot carries its last crystal, one step from its base."""
    state = make_state([".B....", *[EMPTY] * 4, "....R."], rules=RULES)
    state = with_player(state, Side.BLUE, carrying=1, delivered=7)
    return with_player(state, Side.RED, carrying=1, delivered=7)


def golden_state(rows: list[str]) -> GameState:
    """A golden round: everything delivered, the golden crystal at ``G``."""
    state = make_state(rows, rules=RULES)
    for side in Side:
        state = with_player(state, side, delivered=8)
    return state


class GoldenAppearsTest(unittest.TestCase):
    def test_golden_appears_when_both_finish_together(self) -> None:
        state = both_one_step_from_home()
        after = play(state, Action.move(LEFT), Action.move(RIGHT))
        self.assertEqual(
            after.golden,
            golden_cell(
                after.map, [p.position for p in after.players.values()]
            ),
        )
        self.assertFalse(after.is_finished)

    def test_golden_does_not_appear_when_one_finishes_first(self) -> None:
        state = both_one_step_from_home()
        after = play(state, Action.move(LEFT))
        self.assertIsNone(after.golden)
        self.assertTrue(after.is_finished)

    def test_golden_does_not_appear_twice(self) -> None:
        state = golden_state(
            [".B....", EMPTY, "..G...", *[EMPTY] * 2, "R....."]
        )
        state = with_player(state, Side.RED, position=Position(4, 5))
        after = play(state)
        self.assertEqual(after.golden, Position(2, 2))


class GoldenCarriedTest(unittest.TestCase):
    def test_golden_is_picked_up_by_either_bot(self) -> None:
        for side, rows in (
            (Side.BLUE, [EMPTY, ".BG...", *[EMPTY] * 3, ".....R"]),
            (Side.RED, ["B.....", "..GR..", *[EMPTY] * 4]),
        ):
            state = golden_state(rows)
            move = Action.move(RIGHT if side is Side.BLUE else LEFT)
            after = (
                play(state, blue=move)
                if side is Side.BLUE
                else play(state, red=move)
            )
            with self.subTest(side=side):
                self.assertTrue(after.player(side).carrying_golden)
                self.assertIsNone(after.golden)
                self.assertTrue(after.golden_round)

    def test_golden_does_not_count_towards_the_carry_limit(self) -> None:
        state = golden_state([EMPTY, ".BG...", *[EMPTY] * 3, ".....R"])
        state = with_player(state, Side.BLUE, carrying=3, delivered=5)
        after = play(state, Action.move(RIGHT))
        blue = after.player(Side.BLUE)
        self.assertEqual((blue.carrying, blue.carrying_golden), (3, True))

    def test_delivering_golden(self) -> None:
        state = golden_state([".B....", *[EMPTY] * 4, ".....R"])
        state = with_player(state, Side.BLUE, carrying_golden=True)
        after = play(state, Action.move(LEFT))
        blue = after.player(Side.BLUE)
        self.assertTrue(blue.delivered_golden)
        self.assertFalse(blue.carrying_golden)
        self.assertTrue(after.is_finished)
        golden_events = [
            e
            for e in after.events
            if e.kind is EventKind.DELIVERED and e.reason == "golden"
        ]
        self.assertEqual(len(golden_events), 1)

    def test_hit_drops_the_golden_crystal(self) -> None:
        state = golden_state([EMPTY, ".B..R.", *[EMPTY] * 4])
        state = with_player(state, Side.RED, carrying_golden=True)
        after = play(state, Action.shoot(RIGHT))
        self.assertFalse(after.player(Side.RED).carrying_golden)
        self.assertEqual(after.golden, Position(4, 0))
        dropped = [
            e
            for e in after.events
            if e.kind is EventKind.CRYSTALS_DROPPED and e.reason == "golden"
        ]
        self.assertEqual(len(dropped), 1)
        after = play(after, Action.move(UP))
        after = play(after, Action.move(RIGHT))
        after = play(after, Action.move(RIGHT))
        after = play(after, Action.move(RIGHT))
        self.assertTrue(after.player(Side.BLUE).carrying_golden)

    def test_dropped_golden_never_lands_on_a_base(self) -> None:
        # Blue is hit one step from its base: the nearest cell is the base,
        # which is not free for the golden crystal.
        state = golden_state([EMPTY, "B.....", EMPTY, EMPTY, "R.....", EMPTY])
        state = with_player(state, Side.BLUE, carrying_golden=True)
        after = play(state, red=Action.shoot(UP))
        self.assertFalse(after.player(Side.BLUE).carrying_golden)
        self.assertIsNotNone(after.golden)
        self.assertNotIn(after.golden, after.map.bases.values())

    def test_disabled_bot_does_not_pick_up_golden(self) -> None:
        state = golden_state(["B.....", ".G....", *[EMPTY] * 3, ".....R"])
        state = with_player(
            state, Side.BLUE, position=Position(1, 1), stunned_turns=1
        )
        after = play(state)
        self.assertFalse(after.player(Side.BLUE).carrying_golden)
        self.assertEqual(after.golden, Position(1, 1))


if __name__ == "__main__":
    unittest.main()
