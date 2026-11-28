"""A bot that never answers: it thinks forever in every turn."""

from arena.api import Action, BotState


class AlwaysHangingBot:
    name = "Always hanging"

    def decide(self, state: BotState) -> Action:
        while state.turn > 0:
            pass
        return Action.wait()
