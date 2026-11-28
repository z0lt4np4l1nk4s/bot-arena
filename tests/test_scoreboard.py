"""Tests for the scoreboard above the map: bot cards and the score."""

import unittest

from arena.engine.modes import Duel, Solo
from arena.gui.scoreboard import Scoreboard
from arena.model.side import Side
from arena.rules import Rules
from gui_support import hidden_root

NAMES = {Side.BLUE: "Hard", Side.RED: "Medium"}


class ScoreboardTest(unittest.TestCase):
    def setUp(self) -> None:
        self.board = Scoreboard(hidden_root(self), Rules())

    def text(self, side: Side, part: str) -> str:
        card = self.board.cards[side]
        return str(getattr(card, part).cget("text"))

    def test_duel_shows_two_cards_and_score(self) -> None:
        self.board.show(Duel().setup_map(1), NAMES, "Duel · seed 1")
        for side in Side:
            with self.subTest(side=side):
                self.assertNotEqual(self.board.cards[side].winfo_manager(), "")
                self.assertEqual(self.text(side, "name_label"), NAMES[side])
                self.assertEqual(self.text(side, "delivered_label"), "0 / 8")
                self.assertIn("carrying 0/3", self.text(side, "status_label"))
        self.assertEqual(self.board.score_label.cget("text"), "0 : 0")
        self.assertEqual(self.board.info_label.cget("text"), "Duel · seed 1")

    def test_solo_hides_red_card(self) -> None:
        self.board.show(Solo().setup_map(1), {Side.BLUE: "Hard"}, "Solo")
        self.assertEqual(self.board.cards[Side.RED].winfo_manager(), "")
        self.assertNotEqual(self.board.cards[Side.BLUE].winfo_manager(), "")
        self.assertEqual(self.board.score_label.cget("text"), "")

    def test_duel_after_solo_shows_red_again(self) -> None:
        self.board.show(Solo().setup_map(1), {Side.BLUE: "Hard"}, "Solo")
        self.board.show(Duel().setup_map(1), NAMES, "Duel")
        self.assertNotEqual(self.board.cards[Side.RED].winfo_manager(), "")

    def test_clear_empties_the_scoreboard(self) -> None:
        self.board.show(Duel().setup_map(1), NAMES, "Duel · seed 1")
        self.board.show(None, {}, "No match selected")
        self.assertEqual(self.text(Side.BLUE, "name_label"), "")
        self.assertEqual(self.board.score_label.cget("text"), "")
        self.assertEqual(
            self.board.info_label.cget("text"), "No match selected"
        )


if __name__ == "__main__":
    unittest.main()
