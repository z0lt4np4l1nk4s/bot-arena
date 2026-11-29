"""Hard: collects cleverly, shoots, sets traps and avoids the opponent's.

This is the most complete example. Each turn it tries, in order:

1. **Shoot** if the opponent stands in a straight line within range and
   no wall is in the way.
2. **Set a trap** a few steps ahead on the opponent's likely path.
3. **Move** towards the golden crystal, the best own crystal or home,
   avoiding the cells where the opponent stood recently, because it may
   have left a trap there.

Only a bot's own crystals can be picked up, so shooting and trapping are
about slowing the opponent down: a hit stuns it and scatters what it
carries, which it then has to collect again.
"""

from collections import deque
from typing import Final

from arena.api import (
    Action,
    BotState,
    Direction,
    OpponentView,
    Position,
    Side,
    bullet_path,
    distance,
    distances_from,
    shortest_path,
)
from arena.bots.registry import register_builtin

# How many of the opponent's recent positions to remember and avoid.
TRAIL_LENGTH: Final = 10
# Which cells of the opponent's path to consider for a trap. Index 0 is
# its next step, so these are the cells 2 to 4 steps ahead of it.
TRAP_STEPS: Final = range(1, 4)


@register_builtin
class HardBot:
    """A bot that combines collecting, shooting and traps."""

    name = "Hard"

    def __init__(self) -> None:
        """Start with an empty memory of the opponent's positions."""
        self.opponent_trail: deque[Position] = deque(maxlen=TRAIL_LENGTH)
        # Where Hard stood and where the golden crystal lay when it last
        # stepped towards it: the same again means it was blocked.
        self.golden_attempt: tuple[Position, Position] | None = None

    def decide(self, state: BotState) -> Action:
        """Shoot, trap or move, in that order of preference."""
        opponent = state.opponent
        if opponent is not None:
            self.opponent_trail.append(opponent.position)
            shot = self.try_shooting(state, opponent)
            trap = shot or self.try_trapping(state, opponent)
            if trap is not None:
                # Not a step: the next one from this cell is no repeat.
                self.golden_attempt = None
                return trap
        action = self.move(state)
        if state.me.is_disabled:
            # Stunned or trapped, Hard stays put whatever it answers; that
            # is no sign of being blocked at the golden crystal.
            self.golden_attempt = None
        return action

    # ------------------------------------------------------------ shooting

    def try_shooting(
        self, state: BotState, opponent: OpponentView
    ) -> Action | None:
        """Shoot if the opponent is in a clear straight line and in range."""
        me = state.me
        if me.shoot_cooldown > 0:
            return None
        # Hitting a stunned bot that carries nothing gains nothing.
        carries = opponent.carrying > 0 or opponent.carrying_golden
        if opponent.stunned_turns > 0 and not carries:
            return None
        for direction in Direction:
            path = bullet_path(
                state.map, me.position, direction, state.rules.bullet_range
            )
            if opponent.position in path:
                return Action.shoot(
                    direction, f"opponent in line {direction.name}"
                )
        return None

    # --------------------------------------------------------------- traps

    def try_trapping(
        self, state: BotState, opponent: OpponentView
    ) -> Action | None:
        """Place a trap on the opponent's path towards its likely goal."""
        me = state.me
        if me.trap_cooldown > 0 or me.free_traps == 0:
            return None
        if opponent.stunned_turns > 0 or opponent.trapped_turns > 0:
            return None
        goal = self.opponent_goal(state, opponent)
        path = shortest_path(state.map, opponent.position, goal)
        taken = {trap.position for trap in state.my_traps}
        bases = set(state.map.bases.values())
        for index in TRAP_STEPS:
            if index >= len(path):
                break
            cell = path[index]
            far_enough = (
                distance(cell, opponent.position)
                >= state.rules.trap_min_distance
            )
            free = cell not in taken and cell not in bases
            if far_enough and free and cell != me.position:
                return Action.trap(
                    cell, f"trap at ({cell.x}, {cell.y}) on its path"
                )
        return None

    def opponent_goal(
        self, state: BotState, opponent: OpponentView
    ) -> Position:
        """Guess where the opponent is heading: a crystal or its base."""
        home = state.map.base_of(opponent.side)
        if opponent.carrying_golden:
            return home
        if state.golden is not None:
            return state.golden
        if opponent.carrying >= state.rules.carry_capacity:
            return home
        steps_to = {
            cell: steps
            for cell in state.opponent_crystals
            if (
                steps := distances_from(state.map, cell).get(opponent.position)
            )
            is not None
        }
        if not steps_to:
            return home
        return min(steps_to, key=lambda cell: (steps_to[cell], cell.y))

    # ------------------------------------------------------------- moving

    def move(self, state: BotState) -> Action:
        """Walk towards the golden crystal, the best crystal, or home."""
        me = state.me
        home = state.map.base_of(me.side)
        if me.carrying_golden:
            return self.step_towards(state, home, "bringing the golden home")
        if state.golden is not None:
            return self.go_for_golden(state, state.golden)
        self.golden_attempt = None
        full = me.carrying >= state.rules.carry_capacity
        target = None if full else self.best_crystal(state)
        if target is None:
            if me.position == home:
                return Action.wait("at home")
            return self.step_towards(
                state, home, f"going home with {me.carrying}"
            )
        return self.step_towards(
            state, target, f"best crystal at ({target.x}, {target.y})"
        )

    def go_for_golden(self, state: BotState, golden: Position) -> Action:
        """Race for the golden crystal, giving way when blocked.

        Two bots that step onto the same cell in the same turn both stay
        where they are, and would do so for ever. Hard then waits on every
        other turn (Blue on odd turns, Red on even ones): the other bot
        gets in, and Hard shoots it to take the crystal back.
        """
        attempt = (state.me.position, golden)
        blocked = self.golden_attempt == attempt
        self.golden_attempt = attempt
        blue = state.me.side is Side.BLUE
        if blocked and (state.turn % 2 == 1) == blue:
            self.golden_attempt = None
            return Action.wait("giving way at the golden, ready to shoot")
        return self.step_towards(state, golden, "racing for the golden")

    def best_crystal(self, state: BotState) -> Position | None:
        """Pick the own crystal with the most crystals per step of walking."""
        best: tuple[float, int, int, int, Position] | None = None
        for cell, count in state.crystals.items():
            # Measured from the crystal: cached for the whole match.
            from_crystal = distances_from(state.map, cell)
            steps = from_crystal.get(state.me.position)
            if steps is None:
                continue
            score = count / (steps + 1)
            candidate = (-score, steps, cell.y, cell.x, cell)
            if best is None or candidate < best:
                best = candidate
        return None if best is None else best[-1]

    def step_towards(
        self, state: BotState, goal: Position, message: str
    ) -> Action:
        """Take a shortest-path step, avoiding suspicious cells if possible.

        Among the neighbours that bring the bot one step closer, a cell
        the opponent did not recently stand on is preferred.
        """
        me = state.me
        to_goal = distances_from(state.map, goal)
        if me.position not in to_goal:
            return Action.wait(f"cannot reach ({goal.x}, {goal.y})")
        closer = [
            direction
            for direction in Direction
            if to_goal.get(me.position.moved(direction))
            == to_goal[me.position] - 1
        ]
        if not closer:
            return Action.wait("already there")
        safe = [
            direction
            for direction in closer
            if me.position.moved(direction) not in self.opponent_trail
        ]
        return Action.move((safe or closer)[0], message)
