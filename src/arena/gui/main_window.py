"""The main window: a side menu and one page at a time.

The pages are Play, Viewer, Editor, History and Series.

Matches run in a background thread; the window polls their events every
50 ms with ``after`` and is the only code that touches tkinter, always on
the main thread. Closing the window stops a running match and waits for
it in the same way, so the window never freezes and no bot process is
left behind.
"""

import time
import tkinter as tk
from collections.abc import Callable
from tkinter import ttk
from typing import Final

from arena.application import Application
from arena.bots.source import BotSource
from arena.gui.dialogs import show_error
from arena.gui.editor_tab import EditorTab
from arena.gui.formatting import result_text
from arena.gui.guide_page import GuidePage
from arena.gui.history_tab import HistoryTab
from arena.gui.icons import IconName
from arena.gui.match_session import MatchSession, find_saved_match_id
from arena.gui.match_viewer import MatchViewer
from arena.gui.play_tab import PlayTab
from arena.gui.series_tab import SeriesTab
from arena.gui.sounds import SoundEffects
from arena.gui.widgets import SideMenu
from arena.model.state import ModeKind
from arena.runtime.bot_check import CheckResult, check_bot_text
from arena.runtime.observers import (
    MatchEvent,
    MatchFailed,
    MatchFinished,
    MatchStarted,
    TurnPlayed,
)
from arena.storage.records import MatchSummary, RecordedMatch

POLL_MS: Final = 50
CLOSE_POLL_MS: Final = 100
CLOSE_WAIT_SECONDS: Final = 10.0
TITLE: Final = "Bot Arena"
# Sent to a page when another page takes its place.
PAGE_HIDDEN: Final = "<<PageHidden>>"
MINIMUM_SIZE: Final = (1100, 700)
# The share of the screen the window takes when it opens.
STARTING_SHARE: Final = 0.85
# The pages in menu order: key, title and icon. Ctrl+1 ... Ctrl+5 follow
# this order.
PAGES: Final = (
    ("play", "Play", IconName.PLAY),
    ("viewer", "Viewer", IconName.VIEWER),
    ("editor", "Editor", IconName.EDITOR),
    ("history", "History", IconName.HISTORY),
    ("series", "Series", IconName.SERIES),
    ("guide", "Guide", IconName.GUIDE),
)


def maximize(window: tk.Tk | tk.Toplevel) -> None:
    """Fill the screen with the window, keeping its title bar.

    Windows and macOS know the "zoomed" state; X11 window managers use the
    ``-zoomed`` attribute instead.
    """
    try:
        window.state("zoomed")
    except tk.TclError:
        try:
            window.attributes("-zoomed", True)
        except tk.TclError:
            # A window manager that cannot maximise: keep the size.
            return


def starting_geometry(
    screen_width: int, screen_height: int, minimum: tuple[int, int]
) -> str:
    """Most of the screen, centred, but never below ``minimum``.

    >>> starting_geometry(2000, 1000, (1100, 700))
    '1700x850+150+75'
    """
    width = max(minimum[0], round(screen_width * STARTING_SHARE))
    height = max(minimum[1], round(screen_height * STARTING_SHARE))
    left = max(0, (screen_width - width) // 2)
    top = max(0, (screen_height - height) // 2)
    return f"{width}x{height}+{left}+{top}"


class MainWindow:
    """Puts the pages into a window and connects them to the matches."""

    def __init__(
        self,
        window: tk.Tk | tk.Toplevel,
        application: Application,
        sounds: SoundEffects,
    ) -> None:
        """Build the window's content.

        Args:
            window: The window to fill; it is destroyed by :meth:`close`.
            application: Builds matches and holds the history.
            sounds: Plays the viewer's sound effects.
        """
        self.window = window
        self.application = application
        self.session = MatchSession(application)
        self.closed = False
        self._closing = False
        # Set when a match has ended but its thread may still be stopping
        # the bots; Start is enabled once the session is really idle.
        self._ending = False
        self._close_deadline = 0.0
        window.title(TITLE)
        window.minsize(*MINIMUM_SIZE)
        self.menu = SideMenu(window, self._on_menu)
        self.menu.pack(side="left", fill="y")
        self.content = ttk.Frame(window)
        self.content.pack(side="left", fill="both", expand=True)
        self.content.rowconfigure(0, weight=1)
        self.content.columnconfigure(0, weight=1)
        self.play_tab = PlayTab(
            self.content,
            application.bot_sources,
            self.start_match,
            self.session.stop,
            application.repository.solo_record,
        )
        self.viewer = MatchViewer(
            self.content, application.settings.rules, sounds
        )
        self.history_tab = HistoryTab(
            self.content,
            application.repository,
            self.open_match,
            self._on_deleted,
        )
        self.editor_tab = EditorTab(
            self.content,
            application.library,
            self._check_bot,
            self.play_tab.refresh_bots,
            lambda: self.menu.invoke("guide"),
        )
        self.series_tab = SeriesTab(
            self.content,
            application.bot_sources,
            application.create_series,
            application.repository,
        )
        self.guide_page = GuidePage(self.content)
        self.history_tab.on_play_again = self.play_again
        self._shown: tk.Widget = self.play_tab
        self._add_pages()
        window.protocol("WM_DELETE_WINDOW", self.close)
        self._timer: str | None = window.after(POLL_MS, self._poll)

    def start_match(
        self,
        mode: ModeKind,
        blue: BotSource,
        red: BotSource | None,
        seed: int,
    ) -> None:
        """Start a match in the background (from the Play tab)."""
        if self._closing:
            return
        try:
            self.session.start(mode, blue, red, seed)
        except RuntimeError as error:
            self.play_tab.show_error(str(error))
            return
        self.play_tab.set_running(True)
        self.play_tab.show_info(f"Playing seed {seed}...")

    def play_again(self, summary: MatchSummary) -> None:
        """Play a saved match again; the Play page shows any problem."""
        self.show_tab(self.play_tab)
        self.play_tab.play_again(summary)

    def open_match(self, match: RecordedMatch) -> None:
        """Show a saved match in the viewer.

        A live match keeps running and is saved when it ends, but the
        viewer no longer follows it.
        """
        self.viewer.show_recorded(match)
        self.show_tab(self.viewer)

    @property
    def current_tab(self) -> str:
        """The name of the page that is shown."""
        return str(self._shown)

    def show_tab(self, tab: tk.Widget) -> None:
        """Bring the page ``tab`` to the front and mark it in the menu."""
        key = self._keys[str(tab)]
        # Hidden pages are taken out of the grid (not destroyed), so Tab
        # never moves the keyboard focus into a page that is not shown.
        if self._shown is not tab:
            self._shown.grid_remove()
            # Pages close their own floating windows (suggestions).
            self._shown.event_generate(PAGE_HIDDEN)
        tab.grid(row=0, column=0, sticky="nsew")
        self._shown = tab
        self.menu.select(key)
        self._refresh_shown(tab)

    @property
    def tab_titles(self) -> list[str]:
        """The titles of the pages, in menu order."""
        return self.menu.titles

    def _add_pages(self) -> None:
        """Stack the pages in one place, add the menu items and keys."""
        pages: dict[str, tk.Widget] = {
            "play": self.play_tab,
            "viewer": self.viewer,
            "editor": self.editor_tab,
            "history": self.history_tab,
            "series": self.series_tab,
            "guide": self.guide_page,
        }
        self._pages = pages
        self._keys = {str(page): key for key, page in pages.items()}
        for number, (key, title, icon) in enumerate(PAGES, start=1):
            self.menu.add_item(key, title, icon)
            self.window.bind(
                f"<Control-Key-{number}>", self._make_shortcut(key)
            )
        self._fix_content_size()
        self.show_tab(self.play_tab)

    def _fix_content_size(self) -> None:
        """Keep the page area as large as the largest page.

        Without this the window would change size with every page, now
        that only the shown page is in the grid.
        """
        # Measured without putting the pages on screen, so none of them
        # flashes up while the window opens.
        self.content.update_idletasks()
        pages = self._pages.values()
        self.content.configure(
            width=max(page.winfo_reqwidth() for page in pages),
            height=max(page.winfo_reqheight() for page in pages),
        )
        self.content.grid_propagate(False)

    def _make_shortcut(
        self, key: str
    ) -> Callable[["tk.Event[tk.Misc]"], None]:
        """A key handler that shows the page ``key`` (a closure)."""

        def shortcut(_event: "tk.Event[tk.Misc]") -> None:
            self.menu.invoke(key)

        return shortcut

    def _on_menu(self, key: str) -> None:
        """The user picked a page in the menu."""
        self.show_tab(self._pages[key])

    def close(self) -> None:
        """Stop a running match, wait for it, then destroy the window.

        Unsaved changes in the Editor are offered for saving first; on
        Cancel the window stays open.
        """
        if self._closing:
            return
        # Typeshed leaves Misc.grab_current unannotated.
        dialog = self.window.grab_current()  # type: ignore[no-untyped-call]
        if dialog is not None:
            # A dialog is open: answer it first.
            self.window.bell()
            return
        if not self.editor_tab.confirm_discard():
            return
        self._closing = True
        self.session.stop()
        self.series_tab.stop()
        self.window.withdraw()
        self._close_deadline = time.monotonic() + CLOSE_WAIT_SECONDS
        self._finish_closing()

    def _finish_closing(self) -> None:
        """Destroy the window once the match thread has ended."""
        self.session.poll(limit=1_000_000)
        self.series_tab.poll()
        waiting = self.session.is_running or self.series_tab.is_running
        if waiting and time.monotonic() < self._close_deadline:
            self.window.after(CLOSE_POLL_MS, self._finish_closing)
            return
        if self._timer is not None:
            self.window.after_cancel(self._timer)
            self._timer = None
        self.window.destroy()
        self.closed = True

    def _poll(self) -> None:
        """Handle the waiting match events, then poll again later."""
        self._timer = None
        if self._closing:
            return
        for event in self.session.poll():
            self._handle(event)
        self.series_tab.poll()
        if self._ending and not self.session.is_running:
            self._ending = False
            self.play_tab.set_running(False)
        self._timer = self.window.after(POLL_MS, self._poll)

    def _handle(self, event: MatchEvent) -> None:
        """Pass one match event to the tabs."""
        if isinstance(event, MatchStarted):
            self.viewer.start_live(event.summary, event.initial_state)
            self.show_tab(self.viewer)
        elif isinstance(event, TurnPlayed):
            if self.viewer.is_live:
                self.viewer.add_turn(event.record)
        elif isinstance(event, MatchFinished):
            self._on_finished(event)
        else:
            self._on_failed(event)

    def _on_finished(self, event: MatchFinished) -> None:
        """A match ended: show where it is saved and allow a new one."""
        summary = event.match.summary
        match_id = find_saved_match_id(self.application.repository, summary)
        if self.viewer.is_live:
            self.viewer.finish_live(event.match, match_id)
        self._ending = True
        self.history_tab.refresh()
        if event.stopped:
            self.play_tab.show_info("The match was stopped and not saved.")
        else:
            self.play_tab.show_info(f"Last match: {result_text(summary)}")

    def _on_failed(self, event: MatchFailed) -> None:
        """A match could not be played: tell the user."""
        self._ending = True
        self.play_tab.show_error(event.message)
        self.show_tab(self.play_tab)
        show_error(self.window, "The match could not start", event.message)

    def _check_bot(self, name: str, text: str) -> CheckResult:
        """Check a bot with the application's rules (in a worker thread)."""
        return check_bot_text(name, text, self.application.settings.rules)

    def _on_deleted(self, match_id: int) -> None:
        """A match was deleted; stop showing it if it is open."""
        if self.viewer.match_id == match_id:
            self.viewer.clear()

    def _refresh_shown(self, page: tk.Widget) -> None:
        """Read the bots or the history again when their page is shown."""
        if page is self.play_tab:
            self.play_tab.refresh_bots()
        elif page is self.history_tab:
            self.history_tab.refresh()
        elif page is self.series_tab:
            self.series_tab.refresh_bots()
