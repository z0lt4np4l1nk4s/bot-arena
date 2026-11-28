"""Tests for managing the user's bot files."""

import stat
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from arena.bots.library import (
    TEMPLATE,
    UserBotLibrary,
    builtin_source,
    copy_of_builtin,
)
from arena.bots.loader import load_bot_class
from arena.bots.registry import builtin_bots
from arena.engine.modes import Duel
from arena.errors import BotFileError
from arena.model.actions import Action
from arena.model.geometry import Position
from arena.model.side import Side


class UserBotLibraryTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name) / "user_bots"
        self.library = UserBotLibrary(self.folder)

    def test_names_are_sorted_and_missing_folder_is_empty(self) -> None:
        self.assertEqual(self.library.names(), [])
        for name in ("zeta", "Alpha", "beta"):
            self.library.create(name, "x = 1\n")
        self.assertEqual(self.library.names(), ["Alpha", "beta", "zeta"])

    def test_files_with_unusual_names_are_listed(self) -> None:
        self.folder.mkdir()
        (self.folder / "my bot.py").write_text("", encoding="utf-8")
        (self.folder / "notes.txt").write_text("", encoding="utf-8")
        self.assertEqual(self.library.names(), ["my bot"])

    def test_create_makes_the_folder(self) -> None:
        path = self.library.create("first", "x = 1\n")
        self.assertEqual(path, self.folder / "first.py")
        self.assertTrue(path.is_file())

    def test_create_read_save_rename_delete(self) -> None:
        self.library.create("bot_one", "a = 1\n")
        self.assertEqual(self.library.read("bot_one"), "a = 1\n")
        self.library.save("bot_one", "a = 2\n")
        self.assertEqual(self.library.read("bot_one"), "a = 2\n")
        self.library.rename("bot_one", "bot_two")
        self.assertEqual(self.library.names(), ["bot_two"])
        self.assertEqual(self.library.read("bot_two"), "a = 2\n")
        self.library.delete("bot_two")
        self.assertEqual(self.library.names(), [])

    def test_invalid_names_are_rejected(self) -> None:
        for name in ("", " ", "../x", "a/b", "a\\b", "my bot", "1bot",
                     "x" * 41, "bot.py", "_hidden"):  # fmt: skip
            with self.subTest(name=name), self.assertRaises(BotFileError):
                self.library.create(name, "x = 1\n")
        self.assertFalse(self.folder.exists() and any(self.folder.iterdir()))

    def test_name_is_stripped(self) -> None:
        self.assertEqual(self.library.check_name("  spaced "), "spaced")

    def test_builtin_names_are_rejected_ignoring_case(self) -> None:
        for name in ("Easy", "hard", "MEDIUM"):
            with self.subTest(name=name), self.assertRaises(BotFileError):
                self.library.check_name(name)

    def test_existing_name_is_rejected(self) -> None:
        self.library.create("taken", "x = 1\n")
        self.library.create("other", "y = 2\n")
        with self.assertRaises(BotFileError) as context:
            self.library.create("taken", "z = 3\n")
        self.assertIn("already exists", str(context.exception))
        with self.assertRaises(BotFileError):
            self.library.rename("other", "taken")
        self.assertEqual(self.library.read("taken"), "x = 1\n")

    def test_missing_bot_is_an_error(self) -> None:
        for action in (
            lambda: self.library.read("ghost"),
            lambda: self.library.rename("ghost", "spirit"),
            lambda: self.library.delete("ghost"),
            lambda: self.library.save("ghost", "x = 1\n"),
        ):
            with self.subTest(), self.assertRaises(BotFileError):
                action()

    def test_text_that_is_not_utf8_is_a_bot_file_error(self) -> None:
        self.folder.mkdir()
        self.library.path_of("legacy").write_bytes(
            "# \u010d\n".encode("cp1250")
        )
        with self.assertRaises(BotFileError) as context:
            self.library.read("legacy")
        self.assertIn("legacy", str(context.exception))

    def test_write_failure_is_a_bot_file_error(self) -> None:
        path = self.library.create("locked", "x = 1\n")
        path.chmod(stat.S_IREAD)
        self.addCleanup(path.chmod, stat.S_IREAD | stat.S_IWRITE)
        with self.assertRaises(BotFileError):
            self.library.save("locked", "x = 2\n")

    def test_saved_text_uses_unix_line_endings(self) -> None:
        self.library.create("lines", "a = 1\r\nb = 2\n")
        raw = (self.folder / "lines.py").read_bytes()
        self.assertEqual(raw, b"a = 1\nb = 2\n")

    def test_template_is_a_working_bot(self) -> None:
        path = self.library.create("starter", TEMPLATE)
        bot = load_bot_class(path)()
        duel = Duel()
        view = duel.state_for_bot(duel.setup_map(1), Side.BLUE)
        self.assertIsInstance(bot.decide(view), Action)

    def test_template_goes_for_golden(self) -> None:
        path = self.library.create("starter", TEMPLATE)
        bot = load_bot_class(path)()
        duel = Duel()
        start = duel.setup_map(1)
        golden = Position(9, 10)
        state = replace(
            start, crystals={Side.BLUE: {}, Side.RED: {}}, golden=golden
        )
        action = bot.decide(duel.state_for_bot(state, Side.BLUE))
        self.assertIn("golden", action.message)

    def test_copy_of_every_builtin_loads(self) -> None:
        for name in builtin_bots():
            with self.subTest(bot=name):
                copy_name = f"copy_of_{name.lower()}"
                text = copy_of_builtin(builtin_source(name), copy_name)
                self.assertNotIn("register_builtin", text)
                path = self.library.create(copy_name, text)
                self.assertEqual(load_bot_class(path).name, copy_name)


class CopyOfBuiltinTest(unittest.TestCase):
    def test_only_the_first_class_name_changes(self) -> None:
        source = (
            "from arena.bots.registry import register_builtin\n"
            "\n"
            "@register_builtin\n"
            "class EasyBot:\n"
            '    name = "Easy"\n'
            "    other = 'name = \"Keep\"'\n"
        )
        self.assertEqual(
            copy_of_builtin(source, "mine"),
            "\nclass EasyBot:\n"
            '    name = "mine"\n'
            "    other = 'name = \"Keep\"'\n",
        )


if __name__ == "__main__":
    unittest.main()
