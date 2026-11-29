"""Check a bot's code the way a match would load it.

The text is compiled first, which finds syntax errors without running
anything. Then it is started in its own process with
:class:`~arena.runtime.bot_process.BotProcess`, exactly as in a match,
so a bot that crashes or hangs while loading cannot harm the caller.
"""

import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from arena.bots.source import BotSource
from arena.errors import BotLoadError
from arena.rules import Rules
from arena.runtime.bot_process import BotProcess
from arena.utilities.decorators import log_exceptions


@dataclass(frozen=True)
class CheckResult:
    """The outcome of a check; ``line`` points at the problem, if known."""

    ok: bool
    message: str
    line: int | None = None


@log_exceptions("runtime")
def check_bot_text(name: str, text: str, rules: Rules) -> CheckResult:
    """Check whether ``text`` is a bot that can play.

    This blocks for up to the bot process's start-up time, so a window
    calls it from a background thread.

    Args:
        name: The bot's name (its file name without ``.py``).
        text: The bot's code, saved or not.
        rules: The rules the bot process gets.

    Returns:
        Whether the bot is ready, with a message and the error line.
    """
    try:
        compile(text, f"{name}.py", "exec")
    except SyntaxError as error:
        return CheckResult(False, f"SyntaxError: {error.msg}", error.lineno)
    folder = Path(tempfile.mkdtemp(prefix="bot-check-"))
    try:
        path = folder / f"{name}.py"
        path.write_text(text, encoding="utf-8")
        process = BotProcess(BotSource.from_file(path), rules)
        try:
            process.start()
        except BotLoadError as error:
            return CheckResult(False, error.reason, error.line)
        finally:
            process.stop()
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    return CheckResult(True, f"Bot '{name}' is ready to play.")
