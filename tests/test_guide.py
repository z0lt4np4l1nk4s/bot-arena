"""Tests for the guide: generated reference and hand-written parts."""

import dataclasses
import inspect
import unittest
from collections.abc import Mapping

from arena import api
from arena.gui.guide import (
    DOCUMENTED_CLASSES,
    attribute_descriptions,
    guide_blocks,
    type_text,
)
from arena.model.geometry import Position
from arena.model.state import Trap
from arena.rules import DEFAULT_RULES


def all_text() -> str:
    return "\n".join(
        f"{block.text} {block.detail}" for block in guide_blocks()
    )


class GuideContentTest(unittest.TestCase):
    def test_every_field_is_described(self) -> None:
        for cls in DOCUMENTED_CLASSES:
            described = attribute_descriptions(cls)
            for field in dataclasses.fields(cls):
                with self.subTest(cls=cls.__name__, field=field.name):
                    self.assertTrue(described.get(field.name))

    def test_type_text(self) -> None:
        self.assertEqual(type_text(int), "int")
        self.assertEqual(
            type_text(Mapping[Position, int]), "Mapping[Position, int]"
        )
        self.assertEqual(type_text(Position | None), "Position | None")
        self.assertEqual(type_text(tuple[Trap, ...]), "tuple[Trap, ...]")

    def test_guide_lists_every_api_helper(self) -> None:
        text = all_text()
        for name in api.__all__:
            if inspect.isfunction(getattr(api, name)):
                with self.subTest(helper=name):
                    self.assertIn(name, text)

    def test_guide_lists_every_action(self) -> None:
        text = all_text()
        for action in ("move", "shoot", "trap", "wait"):
            with self.subTest(action=action):
                self.assertIn(f"Action.{action}(", text)

    def test_guide_lists_bot_state_fields_with_types(self) -> None:
        items = [
            block.text for block in guide_blocks() if block.kind == "item"
        ]
        self.assertIn("crystals: Mapping[Position, int]", items)
        self.assertIn("opponent: OpponentView | None", items)

    def test_guide_lists_every_rule(self) -> None:
        items = [
            block.text for block in guide_blocks() if block.kind == "item"
        ]
        for name in ("bullet_range", "carry_capacity", "turn_time_limit_ms"):
            with self.subTest(rule=name):
                self.assertIn(f"rules.{name}: int", items)

    def test_guide_uses_rules_numbers(self) -> None:
        self.assertIn(str(DEFAULT_RULES.turn_time_limit_ms), all_text())

    def test_guide_starts_with_a_heading(self) -> None:
        self.assertEqual(guide_blocks()[0].kind, "heading")


if __name__ == "__main__":
    unittest.main()
