"""Tests for the map, player state and game state."""

import unittest
from dataclasses import replace

from arena.model.geometry import Position
from arena.model.side import Side
from arena.model.state import (
    GameMap,
    GameState,
    ModeKind,
    OpponentView,
    PlayerState,
)

BASES = {Side.BLUE: Position(0, 0), Side.RED: Position(5, 5)}
SMALL_MAP = GameMap(6, frozenset({Position(2, 2)}), BASES)


ONE_EACH = {Side.BLUE: {Position(1, 1): 1}, Side.RED: {Position(4, 4): 1}}


def make_game_state(  # noqa: PLR0913 - one keyword per field is clearest
    *,
    crystals: dict[Side, dict[Position, int]] | None = None,
    blue_carrying: int = 0,
    red_carrying: int = 0,
    turn: int = 0,
    max_turns: int = 200,
    golden: Position | None = None,
) -> GameState:
    """Build a small duel state with one crystal per bot by default."""
    return GameState(
        mode=ModeKind.DUEL,
        turn=turn,
        max_turns=max_turns,
        map=SMALL_MAP,
        crystals=ONE_EACH if crystals is None else crystals,
        players={
            Side.BLUE: PlayerState(
                Side.BLUE, Position(0, 0), carrying=blue_carrying
            ),
            Side.RED: PlayerState(
                Side.RED, Position(5, 5), carrying=red_carrying
            ),
        },
        golden=golden,
    )


def with_player_fields(
    state: GameState, side: Side, **changes: object
) -> GameState:
    """``state`` with some fields of one player changed."""
    # Field names vary per test, so they cannot be typed here.
    player = replace(state.player(side), **changes)  # type: ignore[arg-type]
    return replace(state, players={**state.players, side: player})


class GameMapTest(unittest.TestCase):
    def test_walls_and_outside_are_not_walkable(self) -> None:
        self.assertFalse(SMALL_MAP.is_walkable(Position(2, 2)))
        self.assertFalse(SMALL_MAP.is_walkable(Position(6, 0)))
        self.assertTrue(SMALL_MAP.is_walkable(Position(1, 1)))

    def test_map_is_hashable(self) -> None:
        self.assertEqual(
            hash(SMALL_MAP), hash(GameMap(6, SMALL_MAP.walls, BASES))
        )

    def test_base_of_each_side(self) -> None:
        self.assertEqual(SMALL_MAP.base_of(Side.RED), Position(5, 5))


class PlayerStateTest(unittest.TestCase):
    def test_player_is_disabled_when_stunned_or_trapped(self) -> None:
        player = PlayerState(Side.BLUE, Position(0, 0))
        self.assertFalse(player.is_disabled)
        self.assertTrue(replace(player, stunned_turns=1).is_disabled)
        self.assertTrue(replace(player, trapped_turns=2).is_disabled)

    def test_opponent_view_copies_public_fields(self) -> None:
        player = PlayerState(
            Side.RED, Position(4, 4), carrying=2, delivered=5, free_traps=2
        )
        view = OpponentView.of(player)
        self.assertEqual(
            (view.side, view.position, view.carrying, view.delivered),
            (Side.RED, Position(4, 4), 2, 5),
        )

    def test_opponent_view_shows_the_golden_crystal(self) -> None:
        player = PlayerState(Side.RED, Position(4, 4), carrying_golden=True)
        self.assertTrue(OpponentView.of(player).carrying_golden)

    def test_opponent_view_hides_trap_information(self) -> None:
        view = OpponentView.of(
            PlayerState(
                Side.RED, Position(5, 5), free_traps=2, trap_cooldown=4
            )
        )
        self.assertFalse(hasattr(view, "free_traps"))
        self.assertFalse(hasattr(view, "trap_cooldown"))


class GameStateTest(unittest.TestCase):
    def test_crystals_left_counts_ground_and_carried_per_side(self) -> None:
        state = make_game_state(
            crystals={
                Side.BLUE: {Position(1, 1): 2},
                Side.RED: {Position(4, 4): 1, Position(3, 4): 1},
            },
            blue_carrying=1,
            red_carrying=3,
        )
        self.assertEqual(state.crystals_left(Side.BLUE), 3)
        self.assertEqual(state.crystals_left(Side.RED), 5)

    def test_one_completed_bot_finishes_a_duel(self) -> None:
        state = make_game_state(
            crystals={Side.BLUE: {}, Side.RED: {Position(4, 4): 1}}
        )
        self.assertTrue(state.has_completed(Side.BLUE))
        self.assertFalse(state.has_completed(Side.RED))
        self.assertTrue(state.is_finished)

    def test_carried_crystals_are_not_completed(self) -> None:
        state = make_game_state(
            crystals={Side.BLUE: {}, Side.RED: {Position(4, 4): 1}},
            blue_carrying=1,
        )
        self.assertFalse(state.has_completed(Side.BLUE))
        self.assertFalse(state.is_finished)

    def test_both_completed_is_not_finished(self) -> None:
        state = make_game_state(crystals={Side.BLUE: {}, Side.RED: {}})
        self.assertFalse(state.is_finished)

    def test_delivered_golden_finishes(self) -> None:
        state = make_game_state(crystals={Side.BLUE: {}, Side.RED: {}})
        state = with_player_fields(state, Side.RED, delivered_golden=True)
        self.assertTrue(state.is_finished)

    def test_turn_limit_finishes(self) -> None:
        self.assertTrue(make_game_state(turn=200, max_turns=200).is_finished)

    def test_not_finished_during_play(self) -> None:
        self.assertFalse(make_game_state(turn=10).is_finished)

    def test_golden_round(self) -> None:
        empty: dict[Side, dict[Position, int]] = {Side.BLUE: {}, Side.RED: {}}
        self.assertFalse(make_game_state(crystals=empty).golden_round)
        on_ground = make_game_state(crystals=empty, golden=Position(3, 2))
        self.assertTrue(on_ground.golden_round)
        carried = with_player_fields(
            make_game_state(crystals=empty), Side.BLUE, carrying_golden=True
        )
        self.assertTrue(carried.golden_round)

    def test_solo_finishes_when_blue_completes(self) -> None:
        solo = replace(
            make_game_state(crystals={Side.BLUE: {}}),
            mode=ModeKind.SOLO,
            players={Side.BLUE: PlayerState(Side.BLUE, Position(0, 0))},
        )
        self.assertTrue(solo.is_finished)
        unfinished = replace(solo, crystals={Side.BLUE: {Position(1, 1): 1}})
        self.assertFalse(unfinished.is_finished)

    def test_a_side_without_crystals_has_none_left(self) -> None:
        solo = make_game_state(crystals={Side.BLUE: {Position(1, 1): 1}})
        self.assertEqual(solo.crystals_left(Side.RED), 0)

    def test_player_lookup(self) -> None:
        state = make_game_state(blue_carrying=2)
        self.assertEqual(state.player(Side.BLUE).carrying, 2)


if __name__ == "__main__":
    unittest.main()
