"""Tests for the helper that builds game states from text pictures."""

import unittest

from arena.model.geometry import Position
from arena.model.side import Side
from builders import make_state


class MakeStateTest(unittest.TestCase):
    def test_picture_reads_both_colours_and_golden(self) -> None:
        state = make_state(["B*+.", ".3G.", "....", "...R"])
        self.assertEqual(
            state.crystals,
            {
                Side.BLUE: {Position(1, 0): 1, Position(1, 1): 3},
                Side.RED: {Position(2, 0): 1},
            },
        )
        self.assertEqual(state.golden, Position(2, 1))

    def test_solo_picture_has_only_blue_crystals(self) -> None:
        state = make_state(["B*..", "....", "....", "...."])
        self.assertEqual(state.crystals, {Side.BLUE: {Position(1, 0): 1}})


if __name__ == "__main__":
    unittest.main()
