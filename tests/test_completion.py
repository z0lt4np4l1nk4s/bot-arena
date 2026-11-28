"""Tests for suggesting names while a bot is written."""

import unittest

from arena.gui.completion import Completion, completions


def suggest(source: str) -> list[str]:
    """The suggested names with the cursor at the end of ``source``."""
    lines = source.split("\n")
    found = completions(source, len(lines), len(lines[-1]))
    return [completion.text for completion in found]


def details(source: str) -> dict[str, str]:
    """Each suggestion's detail, cursor at the end of ``source``."""
    lines = source.split("\n")
    found = completions(source, len(lines), len(lines[-1]))
    return {completion.text: completion.detail for completion in found}


class MemberCompletionTest(unittest.TestCase):
    def test_members_of_state(self) -> None:
        names = suggest("        state.")
        for name in ("me", "opponent", "map", "crystals", "rules", "turn"):
            self.assertIn(name, names)
        self.assertNotIn("__init__", names)

    def test_members_of_state_me(self) -> None:
        names = suggest("x = state.me.")
        for name in ("position", "carrying", "shoot_cooldown", "is_disabled"):
            self.assertIn(name, names)

    def test_members_of_deeper_paths(self) -> None:
        self.assertIn("x", suggest("state.me.position."))
        self.assertIn("is_walkable", suggest("state.map."))
        self.assertIn("carry_capacity", suggest("state.rules."))
        self.assertIn("carrying", suggest("state.opponent."))

    def test_action_constructors_with_signatures(self) -> None:
        found = details("return Action.")
        for name in ("move", "shoot", "trap", "wait"):
            self.assertIn(name, found)
        self.assertEqual(
            found["move"], "move(direction: Direction, message: str = '')"
        )

    def test_direction_members(self) -> None:
        names = suggest("Direction.")
        for name in ("UP", "DOWN", "LEFT", "RIGHT", "opposite"):
            self.assertIn(name, names)

    def test_rules_show_their_default(self) -> None:
        self.assertEqual(
            details("state.rules.bullet")["bullet_range"], "int, default 5"
        )

    def test_assignment_is_followed(self) -> None:
        source = "me = state.me\nwhere = me.pos"
        self.assertEqual(suggest(source), ["position"])

    def test_prefix_filters_ignoring_case(self) -> None:
        self.assertEqual(
            suggest("state.me.CARR"), ["carrying", "carrying_golden"]
        )

    def test_unknown_object_gives_nothing(self) -> None:
        self.assertEqual(suggest("something.unknown."), [])
        self.assertEqual(suggest("state.crystals."), [])


class NameCompletionTest(unittest.TestCase):
    def test_names_without_a_dot(self) -> None:
        source = "target_cell = 1\nreturn ta"
        self.assertIn("target_cell", suggest(source))
        self.assertIn("len", suggest("x = le"))
        self.assertIn("next_step", suggest("next_"))
        self.assertIn("while", suggest("whi"))

    def test_details_say_where_a_name_comes_from(self) -> None:
        self.assertEqual(details("whi")["while"], "keyword")
        self.assertEqual(details("le")["len"], "built-in")
        self.assertEqual(details("next_")["next_step"], "from arena.api")

    def test_the_typed_word_itself_is_not_suggested(self) -> None:
        self.assertNotIn("tar", suggest("tar"))

    def test_results_are_sorted_unique_and_limited(self) -> None:
        names = suggest("")
        self.assertLessEqual(len(names), 50)
        self.assertEqual(len(names), len(set(names)))
        found = suggest("s")
        self.assertEqual(found, sorted(found, key=str.casefold))

    def test_cursor_in_the_middle_of_a_line(self) -> None:
        source = "x = state.me.ca + 1"
        found = completions(source, 1, len("x = state.me.ca"))
        self.assertEqual(
            [c.text for c in found], ["carrying", "carrying_golden"]
        )

    def test_broken_code_does_not_raise(self) -> None:
        for source in ('x = "open', "def (:\n  state.", "\t\t]]]", ""):
            with self.subTest(source=source):
                completions(source, 1, 0)
        self.assertIsInstance(Completion("a", "b"), Completion)

    def test_cursor_outside_the_text_gives_nothing(self) -> None:
        self.assertEqual(completions("x = 1", 5, 3), [])


if __name__ == "__main__":
    unittest.main()
