"""Tests for the check toast: checking, success and error."""

import unittest

from applications import wait_for
from arena.gui.toast import SPIN_MS, Toast
from gui_support import click, hidden_root


class ToastTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = hidden_root(self)
        self.lines: list[int] = []
        self.toast = Toast(self.root, self.lines.append)

    def test_starts_hidden(self) -> None:
        self.assertEqual(self.toast.state, "hidden")
        self.assertEqual(self.toast.winfo_manager(), "")

    def test_checking_spins_until_replaced(self) -> None:
        self.toast.show_checking()
        self.assertEqual(self.toast.state, "checking")
        before = self.toast.spinner_angle
        self.assertTrue(
            wait_for(
                lambda: self.toast.spinner_angle != before,
                SPIN_MS * 10 / 1000,
                self.root.update,
            )
        )

    def test_success_hides_by_itself(self) -> None:
        self.toast.show_success("Check passed")
        self.assertEqual(self.toast.state, "success")
        self.assertEqual(self.toast.message_label.cget("text"), "Check passed")
        self.assertTrue(
            wait_for(lambda: self.toast.state == "hidden", 5, self.root.update)
        )

    def test_error_stays_and_closes_with_the_button(self) -> None:
        self.toast.show_error("SyntaxError: expected ':'", 36)
        self.assertEqual(self.toast.state, "error")
        self.assertEqual(self.toast.line_label.cget("text"), "line 36")
        self.toast.close_button.invoke()
        self.assertEqual(self.toast.state, "hidden")

    def test_error_without_line_has_no_link(self) -> None:
        self.toast.show_error("no bot class", None)
        self.assertEqual(self.toast.line_label.cget("text"), "")

    def test_line_link_calls_back(self) -> None:
        self.toast.show_error("SyntaxError", 12)
        click(self.toast.line_label)
        self.assertEqual(self.lines, [12])

    def test_new_check_replaces_an_error(self) -> None:
        self.toast.show_error("SyntaxError", 12)
        self.toast.show_checking()
        self.assertEqual(self.toast.state, "checking")
        self.assertEqual(self.toast.line_label.cget("text"), "")

    def test_destroy_cancels_timers(self) -> None:
        self.toast.show_checking()
        self.toast.destroy()
        timers = self.root.tk.call("after", "info")
        self.assertEqual(len(timers), 0)


if __name__ == "__main__":
    unittest.main()
