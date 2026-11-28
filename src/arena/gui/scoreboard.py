"""The scoreboard above the map: one card per bot and the score between.

Like a sports match: Blue on the left, the score in the middle, Red on
the right. In solo only Blue's card is shown.
"""

import tkinter as tk
from collections.abc import Mapping
from typing import Literal

from arena.gui.formatting import centre_score, delivered_text, player_status
from arena.gui.theme import (
    BODY_FONT,
    MIDNIGHT,
    SCORE_FONT,
    SIDE_COLOURS,
    SIDE_LIGHT_COLOURS,
    SMALL_FONT,
)
from arena.gui.widgets import Card
from arena.model.side import Side
from arena.model.state import GameState
from arena.rules import Rules


class PlayerCard(Card):
    """One bot: its name, delivered crystals and what it can do."""

    def __init__(self, master: tk.Misc, side: Side) -> None:
        """Create an empty card for ``side``.

        Args:
            master: The parent widget.
            side: Blue gets its stripe on the left, Red on the right.
        """
        super().__init__(
            master,
            stripe=SIDE_COLOURS[side],
            stripe_side="left" if side is Side.BLUE else "right",
        )
        anchor: Literal["w", "e"] = "w" if side is Side.BLUE else "e"
        self.name_label = self._label(BODY_FONT, SIDE_LIGHT_COLOURS[side])
        self.delivered_label = self._label(SCORE_FONT, MIDNIGHT.text)
        self.status_label = self._label(SMALL_FONT, MIDNIGHT.muted)
        for label in (
            self.name_label,
            self.delivered_label,
            self.status_label,
        ):
            label.configure(anchor=anchor)
            label.pack(fill="x")

    def show(self, name: str, delivered: str, status: str) -> None:
        """Show the bot's name, delivered crystals and status line."""
        self.name_label.configure(text=name)
        self.delivered_label.configure(text=delivered)
        self.status_label.configure(text=status)

    def _label(self, font: str, colour: str) -> tk.Label:
        """A label on the card's surface."""
        return tk.Label(
            self.body,
            font=font,
            background=MIDNIGHT.surface,
            foreground=colour,
        )


class Scoreboard(tk.Frame):
    """Both bots' cards and the score of the shown turn."""

    def __init__(self, master: tk.Misc, rules: Rules) -> None:
        """Create an empty scoreboard.

        Args:
            master: The parent widget.
            rules: For the carry capacity in the status lines.
        """
        super().__init__(master, background=MIDNIGHT.background)
        self.rules = rules
        self.cards = {side: PlayerCard(self, side) for side in Side}
        self.cards[Side.BLUE].grid(row=0, column=0, sticky="nsew")
        self.cards[Side.RED].grid(row=0, column=2, sticky="nsew")
        middle = tk.Frame(self, background=MIDNIGHT.background)
        middle.grid(row=0, column=1, padx=24)
        self.score_label = tk.Label(
            middle,
            font=SCORE_FONT,
            background=MIDNIGHT.background,
            foreground=MIDNIGHT.accent_text,
        )
        self.score_label.pack()
        self.info_label = tk.Label(
            middle,
            font=SMALL_FONT,
            background=MIDNIGHT.background,
            foreground=MIDNIGHT.muted,
        )
        self.info_label.pack()
        self.columnconfigure(0, weight=1, uniform="cards")
        self.columnconfigure(2, weight=1, uniform="cards")

    def show(
        self,
        state: GameState | None,
        names: Mapping[Side, str],
        info: str,
    ) -> None:
        """Show ``state``, or empty cards when there is no match.

        Args:
            state: The shown turn's state.
            names: The bots' names by side.
            info: The line under the score (mode, seed, golden crystal).
        """
        self.info_label.configure(text=info)
        if state is None:
            for card in self.cards.values():
                card.show("", "", "")
            self.score_label.configure(text="")
            return
        for side, card in self.cards.items():
            if side not in state.players:
                card.grid_remove()
                continue
            card.grid()
            card.show(
                names.get(side, ""),
                delivered_text(state, side),
                player_status(state.player(side), self.rules),
            )
        self.score_label.configure(text=centre_score(state))
