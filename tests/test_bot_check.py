"""Tests for checking a bot's text in a separate process."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from arena.bots.library import template_source
from arena.rules import Rules
from arena.runtime.bot_check import CheckResult, check_bot_text

EMPTY = template_source("Empty", "my_bot")
RULES = Rules(turn_time_limit_ms=200, bot_kill_timeout_ms=600)
TWO_BOTS = """\
class One:
    name = "One"

    def decide(self, state):
        return None


class Two:
    name = "Two"

    def decide(self, state):
        return None
"""


class CheckBotTextTest(unittest.TestCase):
    def test_good_bot_is_ready(self) -> None:
        self.assertEqual(
            check_bot_text("my_bot", EMPTY, RULES),
            CheckResult(True, "Bot 'my_bot' is ready to play."),
        )

    def test_syntax_error_reports_line_without_a_process(self) -> None:
        with mock.patch(
            "arena.runtime.bot_check.BotProcess",
            side_effect=AssertionError("no process for a syntax error"),
        ):
            result = check_bot_text("broken", "a = 1\nb = 2\nif x\n", RULES)
        self.assertFalse(result.ok)
        self.assertEqual(result.line, 3)
        self.assertIn("SyntaxError", result.message)

    def test_crash_at_import_reports_line(self) -> None:
        result = check_bot_text(
            "crashing", 'x = 1\nraise ValueError("boom")\n', RULES
        )
        self.assertFalse(result.ok)
        self.assertEqual(result.line, 2)
        self.assertIn("ValueError", result.message)
        self.assertNotIn("(line", result.message)

    def test_missing_bot_class_is_reported(self) -> None:
        result = check_bot_text("empty", "x = 1\n", RULES)
        self.assertFalse(result.ok)
        self.assertIn("no bot class found", result.message)
        self.assertIsNone(result.line)

    def test_two_bot_classes_are_reported(self) -> None:
        result = check_bot_text("twins", TWO_BOTS, RULES)
        self.assertFalse(result.ok)
        self.assertIn("several bot classes", result.message)

    def test_temporary_files_are_removed(self) -> None:
        with tempfile.TemporaryDirectory() as outer:
            folder = Path(outer) / "check"
            folder.mkdir()
            with mock.patch(
                "arena.runtime.bot_check.tempfile.mkdtemp",
                return_value=str(folder),
            ):
                check_bot_text("my_bot", EMPTY, RULES)
            self.assertFalse(folder.exists())


if __name__ == "__main__":
    unittest.main()
