"""A hidden tkinter root for widget tests.

Creating and destroying many ``Tk`` roots in one process makes ttk print
errors about destroyed applications, so all widget tests share one
withdrawn root and only their own widgets are destroyed after each test.
"""

import gc
import re
import tkinter as tk
import unittest

from arena.gui.theme import apply_theme

_shared_roots: list[tk.Tk] = []


def hidden_root(test_case: unittest.TestCase) -> tk.Tk:
    """The shared withdrawn root; the test's widgets are removed after it.

    It uses the window's dark theme, so named fonts and styles exist.
    Skips the test when there is no display to open a window on.
    """
    if not _shared_roots:
        try:
            root = tk.Tk()
        except tk.TclError as error:
            message = f"no display for tkinter: {error}"
            raise unittest.SkipTest(message) from error
        root.withdraw()
        apply_theme(root)
        _shared_roots.append(root)
    root = _shared_roots[0]
    test_case.addCleanup(remove_widgets, root)
    return root


def click(widget: tk.Misc) -> None:
    """Run the widget's left-click binding, as a real click would."""
    run_binding(widget, "<Button-1>")


def run_binding(widget: tk.Misc, sequence: str) -> None:
    """Run the widget's own binding for ``sequence``.

    Generated mouse and key events are dropped by windows that are not
    shown or have no focus, and the shared root is hidden; so the
    binding's script is run directly, with its event fields filled in
    (``%W`` is the widget, every other field 0).
    """
    script = str(widget.bind(sequence))
    filled = re.sub(
        r"%(.)",
        lambda field: str(widget) if field.group(1) == "W" else "0",
        script,
    )
    # A handler that returns "break" makes Tk run ``break``; a loop that
    # runs once gives it something to leave, as event handling would.
    widget.tk.eval(f"while 1 {{\n{filled}\nbreak\n}}")


def item_option(canvas: tk.Canvas, item: int, option: str) -> str:
    """One option of a canvas item, as text."""
    # Typeshed leaves Canvas.itemcget unannotated, so wrap it once here.
    return str(canvas.itemcget(item, option))  # type: ignore[no-untyped-call]


def remove_widgets(root: tk.Tk) -> None:
    """Destroy every widget a test put on the root, and pending timers."""
    # In a function of its own, so no local variable keeps the last
    # destroyed widget alive while it is collected below.
    _destroy_children(root)
    # Events caused by the destruction (e.g. focus leaving) may start new
    # timers, so they are handled before the timers are cancelled.
    root.update()
    for timer in root.tk.call("after", "info"):
        root.after_cancel(timer)
    # Destroyed widgets sit in reference cycles; collecting them here
    # keeps Tk clean-up (fonts, variables) off the other threads.
    gc.collect()


def _destroy_children(root: tk.Tk) -> None:
    """Destroy every widget on the root."""
    for child in root.winfo_children():
        child.destroy()
