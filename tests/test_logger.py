"""Tests for the application logger and its settings."""

import logging
import tempfile
import unittest
from pathlib import Path

from arena.utilities.logger import (
    LogLevel,
    LogSettings,
    configure_logging,
    get_logger,
    shutdown_logging,
)


class ConfigureLoggingTest(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.log_file = Path(directory.name) / "test.log"
        self.logger = get_logger("example")

    def tearDown(self) -> None:
        # Back to dropping records silently, as at the start: with no
        # handler at all, Python would print later tests' logs.
        shutdown_logging()

    def test_after_shutdown_records_are_dropped_silently(self) -> None:
        configure_logging(LogSettings(log_file=self.log_file))
        shutdown_logging()
        handlers = logging.getLogger("arena").handlers
        self.assertEqual(
            [type(handler) for handler in handlers], [logging.NullHandler]
        )

    def written(self) -> str:
        """Return what the log file contains after flushing."""
        for handler in logging.getLogger("arena").handlers:
            handler.flush()
        return self.log_file.read_text(encoding="utf-8")

    def configure(self, level: LogLevel, message_format: str = "") -> None:
        """Configure logging to the temporary file at ``level``."""
        settings = LogSettings(level, self.log_file)
        if message_format:
            settings = LogSettings(level, self.log_file, message_format)
        configure_logging(settings)

    def test_warning_level_skips_info(self) -> None:
        self.configure(LogLevel.WARNING)
        self.logger.info("quiet info")
        self.logger.warning("loud warning")
        text = self.written()
        self.assertIn("loud warning", text)
        self.assertNotIn("quiet info", text)

    def test_debug_level_writes_everything(self) -> None:
        self.configure(LogLevel.DEBUG)
        self.logger.debug("tiny detail")
        self.assertIn("tiny detail", self.written())

    def test_error_level_writes_only_errors(self) -> None:
        self.configure(LogLevel.ERROR)
        self.logger.warning("not this")
        self.logger.error("only this")
        text = self.written()
        self.assertIn("only this", text)
        self.assertNotIn("not this", text)

    def test_reconfiguring_replaces_the_file_handler(self) -> None:
        self.configure(LogLevel.WARNING)
        self.configure(LogLevel.INFO)
        file_handlers = [
            handler
            for handler in logging.getLogger("arena").handlers
            if isinstance(handler, logging.FileHandler)
        ]
        self.assertEqual(len(file_handlers), 1)

    def test_custom_format_is_used(self) -> None:
        self.configure(LogLevel.INFO, "[%(levelname)s] %(message)s")
        self.logger.info("hello")
        self.assertEqual(self.written().strip(), "[INFO] hello")

    def test_get_logger_lives_under_arena(self) -> None:
        self.assertEqual(self.logger.name, "arena.example")

    def test_shutdown_closes_the_log_file(self) -> None:
        self.configure(LogLevel.INFO)
        self.logger.info("last words")
        shutdown_logging()
        self.log_file.unlink()  # fails on Windows if the file is still open
        self.assertFalse(self.log_file.exists())

    def test_default_settings(self) -> None:
        settings = LogSettings()
        self.assertIs(settings.level, LogLevel.WARNING)
        self.assertEqual(settings.log_file, Path("arena.log"))


class LogLevelTest(unittest.TestCase):
    def test_level_from_name_is_case_insensitive(self) -> None:
        self.assertIs(LogLevel.from_name("info"), LogLevel.INFO)
        self.assertIs(LogLevel.from_name("Debug"), LogLevel.DEBUG)

    def test_unknown_level_name_lists_valid_names(self) -> None:
        with self.assertRaises(ValueError) as context:
            LogLevel.from_name("loud")
        self.assertIn("ERROR, WARNING, INFO, DEBUG", str(context.exception))


if __name__ == "__main__":
    unittest.main()
