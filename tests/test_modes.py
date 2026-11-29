"""Tests for the game modes (Duel and Solo)."""

import unittest
from dataclasses import replace

from arena.engine.modes import Duel, GameMode, ModeRegistry, Solo
from arena.model.actions import Action
from arena.model.geometry import Direction, Position
from arena.model.side import Side
from arena.model.state import (
    EventKind,
    GameState,
    ModeKind,
    OpponentView,
)
from arena.rules import Rules
from builders import with_player


def free_cell(state: GameState) -> Position:
    """A walkable cell away from both bots: the crystal nearest Blue."""
    return min(state.crystals[Side.BLUE], key=lambda cell: cell.x + cell.y)


class RegistryTest(unittest.TestCase):
    def test_create_returns_registered_mode(self) -> None:
        self.assertIsInstance(GameMode.create(ModeKind.DUEL), Duel)
        self.assertIsInstance(GameMode.create(ModeKind.SOLO), Solo)

    def test_modes_are_registered_by_their_metaclass(self) -> None:
        self.assertIs(type(GameMode), ModeRegistry)
        self.assertEqual(
            ModeRegistry.modes, {ModeKind.DUEL: Duel, ModeKind.SOLO: Solo}
        )

    def test_a_mode_without_its_own_kind_is_not_registered(self) -> None:
        # A helper subclass (here, a duel with a twist) keeps Duel's kind
        # and must not take Duel's place in the registry.
        class TwistedDuel(Duel):
            pass

        self.assertIs(ModeRegistry.modes[ModeKind.DUEL], Duel)
        self.assertIsInstance(TwistedDuel(), Duel)

    def test_base_class_cannot_be_instantiated(self) -> None:
        with self.assertRaises(TypeError):
            GameMode()  # type: ignore[abstract]


class SetupTest(unittest.TestCase):
    def test_duel_setup(self) -> None:
        state = Duel().setup_map(5)
        self.assertEqual(state.mode, ModeKind.DUEL)
        self.assertEqual(state.player(Side.BLUE).position, Position(0, 0))
        self.assertEqual(state.player(Side.RED).position, Position(19, 19))
        self.assertEqual(state.player(Side.RED).free_traps, 3)
        self.assertEqual((state.turn, state.max_turns), (0, 500))
        self.assertEqual(state.crystals_left(Side.BLUE), 9)
        self.assertEqual(state.crystals_left(Side.RED), 9)
        self.assertIsNone(state.golden)

    def test_solo_setup(self) -> None:
        state = Solo().setup_map(5)
        self.assertEqual(state.mode, ModeKind.SOLO)
        self.assertEqual(set(state.players), {Side.BLUE})
        self.assertEqual(state.max_turns, 300)
        self.assertEqual(state.crystals_left(Side.BLUE), 9)

    def test_same_seed_same_start(self) -> None:
        self.assertEqual(Duel().setup_map(9), Duel().setup_map(9))


class BotViewTest(unittest.TestCase):
    def test_bot_sees_own_traps_but_not_opponents(self) -> None:
        duel = Duel()
        state = duel.setup_map(1)
        state = duel.step(state, {Side.BLUE: Action.move(Direction.RIGHT)})
        state = duel.step(state, {Side.BLUE: Action.trap(free_cell(state))})
        blue_view = duel.state_for_bot(state, Side.BLUE)
        red_view = duel.state_for_bot(state, Side.RED)
        self.assertEqual(len(blue_view.my_traps), 1)
        self.assertEqual(red_view.my_traps, ())
        self.assertIsInstance(red_view.opponent, OpponentView)

    def test_bot_view_carries_the_rules(self) -> None:
        duel = Duel(Rules(bullet_range=7))
        view = duel.state_for_bot(duel.setup_map(1), Side.BLUE)
        self.assertEqual(view.rules.bullet_range, 7)

    def test_view_carries_turn_and_map(self) -> None:
        duel = Duel()
        state = duel.setup_map(1)
        view = duel.state_for_bot(state, Side.RED)
        self.assertEqual((view.turn, view.max_turns), (0, 500))
        self.assertEqual(view.map, state.map)
        self.assertEqual(view.me, state.player(Side.RED))

    def test_opponent_refusals_are_hidden(self) -> None:
        duel = Duel()
        state = duel.setup_map(1)
        state = duel.step(state, {Side.BLUE: Action.move(Direction.RIGHT)})
        state = duel.step(state, {Side.BLUE: Action.trap(free_cell(state))})
        state = duel.step(state, {Side.BLUE: Action.trap(free_cell(state))})
        blue_view = duel.state_for_bot(state, Side.BLUE)
        red_view = duel.state_for_bot(state, Side.RED)
        self.assertEqual(len(blue_view.events), 1)
        self.assertEqual(red_view.events, ())

    def test_changing_the_view_does_not_change_the_game(self) -> None:
        duel = Duel()
        state = duel.setup_map(1)
        view = duel.state_for_bot(state, Side.BLUE)
        view.crystals.clear()  # type: ignore[attr-defined]
        self.assertEqual(state.crystals_left(Side.BLUE), 9)

    def test_solo_bot_has_no_opponent(self) -> None:
        solo = Solo()
        state = solo.setup_map(1)
        view = solo.state_for_bot(state, Side.BLUE)
        self.assertIsNone(view.opponent)
        self.assertEqual(view.opponent_crystals, {})

    def test_bot_sees_own_and_opponent_crystals_and_golden(self) -> None:
        duel = Duel()
        state = replace(duel.setup_map(1), golden=Position(9, 10))
        for side, other in ((Side.BLUE, Side.RED), (Side.RED, Side.BLUE)):
            view = duel.state_for_bot(state, side)
            with self.subTest(side=side):
                self.assertEqual(view.crystals, state.crystals[side])
                self.assertEqual(view.opponent_crystals, state.crystals[other])
                self.assertEqual(view.golden, Position(9, 10))


class StepTest(unittest.TestCase):
    def test_step_advances_the_turn(self) -> None:
        duel = Duel()
        self.assertEqual(duel.step(duel.setup_map(1), {}).turn, 1)

    def test_solo_refuses_shoot_and_trap(self) -> None:
        solo = Solo()
        state = solo.setup_map(1)
        for action in [
            Action.shoot(Direction.RIGHT),
            Action.trap(free_cell(state)),
        ]:
            after = solo.step(state, {Side.BLUE: action})
            with self.subTest(action=action.kind):
                self.assertEqual(after.traps, ())
                self.assertEqual(after.player(Side.BLUE).shoot_cooldown, 0)
                self.assertEqual(
                    after.events[0].kind, EventKind.ACTION_REFUSED
                )
                self.assertEqual(after.events[0].reason, "not allowed in solo")


class ResultTest(unittest.TestCase):
    def test_duel_winner_has_more_delivered(self) -> None:
        duel = Duel()
        state = with_player(duel.setup_map(1), Side.RED, delivered=5)
        self.assertIs(duel.winner(state), Side.RED)

    def test_duel_draw_has_no_winner(self) -> None:
        duel = Duel()
        state = with_player(duel.setup_map(1), Side.RED, delivered=4)
        state = with_player(state, Side.BLUE, delivered=4)
        self.assertIsNone(duel.winner(state))

    def test_equal_score_earlier_last_delivery_wins(self) -> None:
        duel = Duel()
        state = with_player(
            duel.setup_map(1), Side.RED, delivered=8, last_delivery_turn=90
        )
        state = with_player(
            state, Side.BLUE, delivered=8, last_delivery_turn=120
        )
        self.assertIs(duel.winner(state), Side.RED)

    def test_equal_score_in_the_same_turn_is_a_draw(self) -> None:
        duel = Duel()
        state = with_player(
            duel.setup_map(1), Side.RED, delivered=8, last_delivery_turn=90
        )
        state = with_player(
            state, Side.BLUE, delivered=8, last_delivery_turn=90
        )
        self.assertIsNone(duel.winner(state))

    def test_first_to_complete_wins_at_once(self) -> None:
        duel = Duel()
        start = duel.setup_map(1)
        state = replace(
            start, crystals={**start.crystals, Side.RED: {}}, turn=60
        )
        state = with_player(state, Side.BLUE, delivered=7)
        state = with_player(state, Side.RED, delivered=4)
        self.assertTrue(duel.is_over(state))
        self.assertIs(duel.winner(state), Side.RED)

    def test_golden_delivery_wins(self) -> None:
        duel = Duel()
        state = replace(
            duel.setup_map(1), crystals={Side.BLUE: {}, Side.RED: {}}
        )
        state = with_player(state, Side.BLUE, delivered=8)
        state = with_player(
            state, Side.RED, delivered=8, delivered_golden=True
        )
        self.assertTrue(duel.is_over(state))
        self.assertIs(duel.winner(state), Side.RED)

    def test_golden_round_ending_at_the_limit_is_a_draw(self) -> None:
        duel = Duel()
        state = replace(
            duel.setup_map(1),
            crystals={Side.BLUE: {}, Side.RED: {}},
            golden=Position(9, 10),
            turn=500,
        )
        for side in Side:
            state = with_player(
                state, side, delivered=8, last_delivery_turn=150
            )
        self.assertTrue(duel.is_over(state))
        self.assertIsNone(duel.winner(state))

    def test_duel_ends_at_turn_500(self) -> None:
        duel = Duel()
        state = duel.setup_map(1)
        self.assertFalse(duel.is_over(replace(state, turn=499)))
        self.assertTrue(duel.is_over(replace(state, turn=500)))

    def test_solo_turns_used_when_all_delivered(self) -> None:
        solo = Solo()
        state = replace(solo.setup_map(1), crystals={Side.BLUE: {}}, turn=57)
        self.assertEqual(solo.turns_used(state), 57)
        self.assertIs(solo.winner(state), Side.BLUE)

    def test_solo_has_only_blue_crystals_from_the_duel_map(self) -> None:
        duel_start, solo_start = Duel().setup_map(4), Solo().setup_map(4)
        self.assertEqual(set(solo_start.crystals), {Side.BLUE})
        self.assertEqual(
            solo_start.crystals[Side.BLUE], duel_start.crystals[Side.BLUE]
        )

    def test_solo_not_finished_returns_none(self) -> None:
        solo = Solo()
        state = replace(solo.setup_map(1), turn=300)
        self.assertIsNone(solo.turns_used(state))
        self.assertIsNone(solo.winner(state))


if __name__ == "__main__":
    unittest.main()
