"""Tests for the fair map generator and the golden crystal's cell."""

import unittest

from arena.errors import MapGenerationError
from arena.map_generator.generator import generate, golden_cell
from arena.map_generator.paths import bfs_distances
from arena.model.geometry import Position
from arena.model.side import Side
from arena.model.state import GameMap
from arena.rules import Rules

RULES = Rules()
SEEDS = range(20)


def distances(game_map: GameMap) -> dict[Side, dict[Position, int]]:
    """Walking distances from each base."""
    return {
        side: bfs_distances(game_map, game_map.base_of(side)) for side in Side
    }


def on_own_half(
    cell: Position, side: Side, walking: dict[Side, dict[Position, int]]
) -> bool:
    """Whether ``cell`` is closer to ``side``'s base than to the other."""
    other = Side.RED if side is Side.BLUE else Side.BLUE
    return walking[side][cell] < walking[other][cell]


class GenerateTest(unittest.TestCase):
    def test_same_seed_gives_same_map(self) -> None:
        self.assertEqual(generate(42, RULES), generate(42, RULES))

    def test_different_seeds_give_different_maps(self) -> None:
        self.assertNotEqual(
            generate(1, RULES)[0].walls, generate(2, RULES)[0].walls
        )

    def test_bases_are_in_opposite_corners(self) -> None:
        game_map, _ = generate(0, RULES)
        self.assertEqual(game_map.base_of(Side.BLUE), Position(0, 0))
        self.assertEqual(game_map.base_of(Side.RED), Position(19, 19))

    def test_walls_are_rotationally_symmetric(self) -> None:
        for seed in SEEDS:
            game_map, _ = generate(seed, RULES)
            with self.subTest(seed=seed):
                for wall in game_map.walls:
                    self.assertIn(wall.rotated(20), game_map.walls)

    def test_red_crystals_mirror_blue_ones(self) -> None:
        for seed in SEEDS:
            _, crystals = generate(seed, RULES)
            with self.subTest(seed=seed):
                mirrored = {
                    cell.rotated(20): count
                    for cell, count in crystals[Side.BLUE].items()
                }
                self.assertEqual(crystals[Side.RED], mirrored)

    def test_counts_match_rules(self) -> None:
        game_map, crystals = generate(7, RULES)
        self.assertEqual(len(game_map.walls), 60)  # 15 % of 400 cells
        for side in Side:
            self.assertEqual(sum(crystals[side].values()), 9)
            self.assertEqual(set(crystals[side].values()), {1})

    def test_colours_never_share_a_cell(self) -> None:
        for seed in SEEDS:
            _, crystals = generate(seed, RULES)
            with self.subTest(seed=seed):
                self.assertTrue(
                    set(crystals[Side.BLUE]).isdisjoint(crystals[Side.RED])
                )

    def test_half_of_each_colour_on_each_half(self) -> None:
        for seed in SEEDS:
            game_map, crystals = generate(seed, RULES)
            walking = distances(game_map)
            for side in Side:
                own = [
                    cell
                    for cell in crystals[side]
                    if on_own_half(cell, side, walking)
                ]
                with self.subTest(seed=seed, side=side):
                    # Nine crystals: five on the own half, four across.
                    self.assertEqual(len(own), 5)

    def test_odd_count_puts_more_on_the_own_half(self) -> None:
        game_map, crystals = generate(3, Rules(crystals_per_bot=5))
        walking = distances(game_map)
        own = [
            cell
            for cell in crystals[Side.BLUE]
            if on_own_half(cell, Side.BLUE, walking)
        ]
        self.assertEqual((len(crystals[Side.BLUE]), len(own)), (5, 3))

    def test_no_crystal_at_equal_distance_or_on_a_base(self) -> None:
        for seed in SEEDS:
            game_map, crystals = generate(seed, RULES)
            walking = distances(game_map)
            for side in Side:
                for cell in crystals[side]:
                    with self.subTest(seed=seed, cell=cell):
                        self.assertNotEqual(
                            walking[Side.BLUE][cell], walking[Side.RED][cell]
                        )
                        self.assertNotIn(cell, game_map.bases.values())

    def test_bases_and_their_neighbours_have_no_walls(self) -> None:
        protected = [
            Position(0, 0),
            Position(1, 0),
            Position(0, 1),
            Position(1, 1),
            Position(19, 19),
            Position(18, 19),
            Position(19, 18),
            Position(18, 18),
        ]
        for seed in SEEDS:
            game_map, _ = generate(seed, RULES)
            with self.subTest(seed=seed):
                for cell in protected:
                    self.assertNotIn(cell, game_map.walls)

    def test_every_crystal_is_reachable(self) -> None:
        for seed in SEEDS:
            game_map, crystals = generate(seed, RULES)
            walking = distances(game_map)
            for side in Side:
                with self.subTest(seed=seed, side=side):
                    self.assertTrue(set(crystals[side]) <= set(walking[side]))

    def test_both_bots_walk_equally_far_to_their_crystals(self) -> None:
        for seed in SEEDS:
            game_map, crystals = generate(seed, RULES)
            walking = distances(game_map)
            with self.subTest(seed=seed):
                self.assertEqual(
                    sorted(walking[Side.BLUE][c] for c in crystals[Side.BLUE]),
                    sorted(walking[Side.RED][c] for c in crystals[Side.RED]),
                )

    def test_impossible_rules_raise(self) -> None:
        with self.assertRaises(MapGenerationError):
            generate(0, Rules(grid_size=6, crystals_per_bot=40))


class GoldenCellTest(unittest.TestCase):
    def test_golden_cell_is_fair_free_and_central(self) -> None:
        game_map, _ = generate(5, RULES)
        walking = distances(game_map)
        cell = golden_cell(game_map, ())
        self.assertEqual(walking[Side.BLUE][cell], walking[Side.RED][cell])
        self.assertTrue(game_map.is_walkable(cell))
        self.assertNotIn(cell, game_map.bases.values())
        candidates = [
            other
            for other in walking[Side.BLUE]
            if walking[Side.RED].get(other) == walking[Side.BLUE][other]
        ]
        centre = 9.5

        def off_centre(other: Position) -> float:
            return abs(other.x - centre) + abs(other.y - centre)

        self.assertEqual(
            off_centre(cell), min(off_centre(other) for other in candidates)
        )

    def test_golden_cell_avoids_bots(self) -> None:
        game_map, _ = generate(5, RULES)
        first = golden_cell(game_map, ())
        second = golden_cell(game_map, (first,))
        self.assertNotEqual(first, second)

    def test_open_map_has_a_central_golden_cell(self) -> None:
        bases = {Side.BLUE: Position(0, 0), Side.RED: Position(3, 3)}
        open_map = GameMap(4, frozenset(), bases)
        # (1, 2) and (2, 1) are equally central; the top-most one wins.
        self.assertEqual(golden_cell(open_map, ()), Position(2, 1))


class ManySeedsTest(unittest.TestCase):
    def test_maps_are_fair_for_many_seeds(self) -> None:
        for seed in range(200):
            game_map, crystals = generate(seed, RULES)
            walking = distances(game_map)
            cell = golden_cell(game_map, ())
            with self.subTest(seed=seed):
                self.assertEqual(
                    crystals[Side.RED],
                    {c.rotated(20): n for c, n in crystals[Side.BLUE].items()},
                )
                own = [
                    c
                    for c in crystals[Side.BLUE]
                    if on_own_half(c, Side.BLUE, walking)
                ]
                self.assertEqual(len(own), 5)
                self.assertEqual(
                    walking[Side.BLUE][cell], walking[Side.RED][cell]
                )


if __name__ == "__main__":
    unittest.main()
