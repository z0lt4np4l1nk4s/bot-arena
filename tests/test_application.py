"""Tests for the composition root and the command line."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

import main
from arena.application import Application, ApplicationSettings
from arena.bots.source import BotSource
from arena.model.state import GameState, ModeKind
from arena.rules import Rules
from arena.storage.records import (
    MatchSummary,
    RecordedMatch,
    TurnRecord,
)
from arena.storage.repository import InMemoryMatchRepository
from arena.storage.sqlite_repository import SqliteMatchRepository

BOT_FILE = """\
from arena.api import Action, BotState


class ABot:
    name = "A bot"

    def decide(self, state: BotState) -> Action:
        return Action.wait()
"""


class HistoryCheckingObserver:
    """Looks at the history when it hears that a match finished."""

    def __init__(self, application: Application) -> None:
        self.application = application
        self.saved_when_finished: int | None = None

    def on_match_started(
        self, summary: MatchSummary, initial_state: GameState
    ) -> None:
        """Not needed."""

    def on_turn(self, record: TurnRecord) -> None:
        """Not needed."""

    def on_match_failed(self, message: str) -> None:
        """Not needed."""

    def on_match_finished(self, match: RecordedMatch, stopped: bool) -> None:
        matches = self.application.repository.list_matches()
        self.saved_when_finished = len(matches)


class ApplicationTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.user_bots = self.folder / "user_bots"
        self.user_bots.mkdir()
        (self.user_bots / "a_bot.py").write_text(BOT_FILE, encoding="utf-8")
        self.repository = InMemoryMatchRepository()
        settings = ApplicationSettings(
            database=self.folder / "unused.db",
            rules=Rules(
                duel_max_turns=20,
                turn_time_limit_ms=200,
                bot_kill_timeout_ms=600,
            ),
            user_bots_folder=self.user_bots,
        )
        self.application = Application(settings, self.repository)
        self.addCleanup(self.application.close)

    def test_bot_sources_lists_builtins_and_user_files(self) -> None:
        names = [source.name for source in self.application.bot_sources()]
        self.assertEqual(names, ["Easy", "Hard", "Medium", "a_bot"])

    def test_library_manages_the_user_bots_folder(self) -> None:
        self.assertEqual(self.application.library.folder, self.user_bots)
        self.application.library.create("b_bot", BOT_FILE)
        names = [source.name for source in self.application.bot_sources()]
        self.assertEqual(names, ["Easy", "Hard", "Medium", "a_bot", "b_bot"])

    def test_created_match_is_saved_after_running(self) -> None:
        runner = self.application.create_match(
            ModeKind.DUEL,
            BotSource.builtin("Medium"),
            BotSource.builtin("Easy"),
        )
        match = runner.run(5)
        self.assertEqual(len(match.turns), 20)
        self.assertEqual(len(self.repository.list_matches()), 1)

    def test_match_is_saved_before_other_observers_hear_the_end(
        self,
    ) -> None:
        observer = HistoryCheckingObserver(self.application)
        runner = self.application.create_match(
            ModeKind.DUEL,
            BotSource.builtin("Medium"),
            BotSource.builtin("Easy"),
            observers=[observer],
        )
        runner.run(5)
        self.assertEqual(observer.saved_when_finished, 1)

    def test_create_series_uses_the_rules(self) -> None:
        run = self.application.create_series(
            BotSource.builtin("Medium"), BotSource.builtin("Easy"), 4, 9
        )
        self.assertEqual(run.total, 4)
        self.assertEqual([job.seed for job in run.jobs], [9, 9, 10, 10])
        self.assertTrue(
            all(
                job.rules is self.application.settings.rules
                for job in run.jobs
            )
        )

    def test_injected_repository_is_used(self) -> None:
        self.assertIs(self.application.repository, self.repository)


class CommandLineTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.database = self.folder / "history.db"

    def run_main(self, *arguments: str) -> tuple[int, str, str]:
        """Run the command line and capture what it prints."""
        output, errors = io.StringIO(), io.StringIO()
        with (
            contextlib.redirect_stdout(output),
            contextlib.redirect_stderr(errors),
        ):
            code = main.main(list(arguments))
        return code, output.getvalue(), errors.getvalue()

    def test_main_plays_and_prints_result(self) -> None:
        code, output, _ = self.run_main(
            "play",
            "Medium",
            "Easy",
            "--seed",
            "2",
            "--database",
            str(self.database),
            "--log-file",
            str(self.folder / "arena.log"),
        )
        self.assertEqual(code, 0)
        self.assertIn("Medium", output)
        with SqliteMatchRepository(self.database) as repository:
            self.assertEqual(len(repository.list_matches()), 1)

    def test_invalid_log_level_is_a_clean_error(self) -> None:
        with self.assertRaises(SystemExit) as context:
            self.run_main("play", "Easy", "--log-level", "loud")
        self.assertEqual(context.exception.code, 2)

    def test_solo_with_a_red_bot_is_an_error(self) -> None:
        with self.assertRaises(SystemExit) as context:
            self.run_main("play", "Easy", "Hard", "--solo")
        self.assertEqual(context.exception.code, 2)

    def test_default_files_are_in_the_project_folder(self) -> None:
        options = main.parse_arguments(["play", "Easy"])
        project = Path(main.__file__).resolve().parent.parent
        self.assertEqual(Path(options.database), project / "arena.db")
        self.assertEqual(Path(options.log_file), project / "arena.log")

    def test_no_command_means_window(self) -> None:
        self.assertEqual(main.parse_arguments([]).command, "gui")

    def test_window_command_accepts_log_level(self) -> None:
        for arguments in (
            ["--log-level", "info"],
            ["gui", "--log-level", "info"],
        ):
            with self.subTest(arguments=arguments):
                options = main.parse_arguments(arguments)
                self.assertEqual(options.command, "gui")
                self.assertEqual(options.log_level, "info")

    def test_window_command_accepts_database(self) -> None:
        options = main.parse_arguments(["--database", "other.db"])
        self.assertEqual(options.database, "other.db")

    def test_main_reports_broken_bot(self) -> None:
        broken = self.folder / "broken.py"
        broken.write_text("def broken(:\n", encoding="utf-8")
        code, _, errors = self.run_main(
            "play",
            str(broken),
            "Easy",
            "--database",
            str(self.database),
            "--log-file",
            str(self.folder / "arena.log"),
        )
        self.assertEqual(code, 2)
        self.assertIn("SyntaxError", errors)


if __name__ == "__main__":
    unittest.main()
