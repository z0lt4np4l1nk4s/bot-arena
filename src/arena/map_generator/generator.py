"""Fair random maps (the Factory for maps).

A map is built from a seed, so the same seed always gives the same map.
Every wall is placed together with its partner on the cell rotated by 180
degrees, and every Blue crystal has a Red partner there, so both bots
face exactly the same map. Half of each bot's crystals lie on its own
half of the map and half on the opponent's.
"""

import random
from collections.abc import Callable, Collection, Iterable
from typing import Final

from arena.errors import MapGenerationError
from arena.map_generator.paths import bfs_distances
from arena.model.geometry import Position
from arena.model.side import Side
from arena.model.state import GameMap
from arena.rules import Rules

MAX_ATTEMPTS: Final = 100


Crystals = dict[Side, dict[Position, int]]


def generate(seed: int, rules: Rules) -> tuple[GameMap, Crystals]:
    """Generate a fair map and both bots' crystals from a seed.

    Args:
        seed: Any integer; equal seeds give equal maps.
        rules: The rules giving the grid size, wall share and crystal count.

    Returns:
        The map and each side's crystals (one crystal per cell).

    Raises:
        MapGenerationError: If no valid map is found in ``MAX_ATTEMPTS``.
    """
    rng = random.Random(seed)
    for _ in range(MAX_ATTEMPTS):
        result = _attempt(rng, rules)
        if result is not None:
            return result
    message = f"no valid map for seed {seed} in {MAX_ATTEMPTS} attempts"
    raise MapGenerationError(message)


def golden_cell(game_map: GameMap, occupied: Collection[Position]) -> Position:
    """The fairest free cell for the golden crystal.

    A cell at the same walking distance from both bases that is not a wall,
    a base or in ``occupied``; of those, the one nearest the centre, then
    the top-most, then the left-most.

    Args:
        game_map: The map of the match.
        occupied: Cells that must stay free (where the bots stand).

    Returns:
        The cell.

    Raises:
        MapGenerationError: If there is no such cell.

    >>> open_map = GameMap(4, frozenset(), _bases(4))
    >>> golden_cell(open_map, [Position(2, 1)])
    Position(x=1, y=2)
    """
    from_blue = bfs_distances(game_map, game_map.base_of(Side.BLUE))
    from_red = bfs_distances(game_map, game_map.base_of(Side.RED))
    blocked = {*occupied, *game_map.bases.values()}
    centre = (game_map.size - 1) / 2
    candidates = [
        cell
        for cell, steps in from_blue.items()
        if from_red.get(cell) == steps and cell not in blocked
    ]
    if not candidates:
        message = "no free cell at equal distance from both bases"
        raise MapGenerationError(message)
    return min(
        candidates,
        key=lambda cell: (
            abs(cell.x - centre) + abs(cell.y - centre),
            cell.y,
            cell.x,
        ),
    )


def _attempt(
    rng: random.Random, rules: Rules
) -> tuple[GameMap, Crystals] | None:
    """Try to build one map; return ``None`` if it is not valid."""
    size = rules.grid_size
    bases = _bases(size)
    protected = _protected_cells(bases.values(), size)

    walls: set[Position] = set()
    wall_target = size * size * rules.wall_percent // 100 // 2 * 2
    if not _place_pairs(
        rng,
        walls,
        wall_target // 2,
        size,
        lambda cell: cell not in protected and cell not in walls,
    ):
        return None

    game_map = GameMap(size, frozenset(walls), bases)
    from_blue = bfs_distances(game_map, bases[Side.BLUE])
    if bases[Side.RED] not in from_blue:
        return None
    from_red = bfs_distances(game_map, bases[Side.RED])
    blue_cells = _place_crystals(rng, rules, game_map, from_blue, from_red)
    if blue_cells is None:
        return None
    ordered = sorted(blue_cells, key=_order)
    crystals = {
        Side.BLUE: dict.fromkeys(ordered, 1),
        Side.RED: dict.fromkeys((cell.rotated(size) for cell in ordered), 1),
    }
    return game_map, crystals


def _place_crystals(
    rng: random.Random,
    rules: Rules,
    game_map: GameMap,
    from_blue: dict[Position, int],
    from_red: dict[Position, int],
) -> set[Position] | None:
    """Choose Blue's crystal cells; each Red one is the rotated cell.

    ``crystals_per_bot - crystals_per_bot // 2`` cells lie on Blue's half
    (closer to the Blue base), the rest on Red's half. Cells at equal
    distance from both bases, bases and unreachable cells are skipped.

    Returns:
        The cells, or ``None`` if there were not enough suitable ones.
    """
    size = game_map.size
    wanted = {
        True: rules.crystals_per_bot - rules.crystals_per_bot // 2,
        False: rules.crystals_per_bot // 2,
    }
    chosen: set[Position] = set()
    used: set[Position] = set()
    cells = [Position(x, y) for y in range(size) for x in range(size)]
    rng.shuffle(cells)
    for cell in cells:
        partner = cell.rotated(size)
        blue_steps, red_steps = from_blue.get(cell), from_red.get(cell)
        if (
            blue_steps is None
            or red_steps is None
            or blue_steps == red_steps
            or cell in used
            or partner in used
            or cell in game_map.bases.values()
        ):
            continue
        own_half = blue_steps < red_steps
        if wanted[own_half] > 0:
            wanted[own_half] -= 1
            chosen.add(cell)
            used.update({cell, partner})
    return chosen if not any(wanted.values()) else None


def _place_pairs(
    rng: random.Random,
    target: set[Position],
    pair_count: int,
    size: int,
    is_free: Callable[[Position], bool],
) -> bool:
    """Add ``pair_count`` symmetric cell pairs to ``target``.

    The cells are shuffled once and taken in that order, so every free
    cell has the same chance and the result depends only on ``rng``.

    Returns:
        ``False`` if there were not enough free cells.
    """
    cells = [Position(x, y) for y in range(size) for x in range(size)]
    rng.shuffle(cells)
    placed = 0
    for cell in cells:
        if placed == pair_count:
            break
        partner = cell.rotated(size)
        if is_free(cell) and is_free(partner):
            target.update({cell, partner})
            placed += 1
    return placed == pair_count


def _bases(size: int) -> dict[Side, Position]:
    """Blue base top-left, Red base bottom-right."""
    return {Side.BLUE: Position(0, 0), Side.RED: Position(size - 1, size - 1)}


def _protected_cells(
    bases: Iterable[Position], size: int
) -> frozenset[Position]:
    """Each base and its eight neighbours that lie on the grid."""
    return frozenset(
        Position(base.x + dx, base.y + dy)
        for base in bases
        for dx in (-1, 0, 1)
        for dy in (-1, 0, 1)
        if Position(base.x + dx, base.y + dy).is_inside(size)
    )


def _order(cell: Position) -> tuple[int, int]:
    """Row-major sort key, so results do not depend on set order."""
    return (cell.y, cell.x)
