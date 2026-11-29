"""Tests for the date fields and their calendar."""

import unittest
from datetime import date

from arena.gui.date_picker import DateField, month_grid, shift_month
from arena.gui.theme import MIDNIGHT
from gui_support import hidden_root


class MonthTest(unittest.TestCase):
    def test_month_grid_starts_on_monday(self) -> None:
        weeks = month_grid(2026, 11)
        # 1 November 2026 is a Sunday.
        self.assertEqual(weeks[0], [0, 0, 0, 0, 0, 0, 1])
        self.assertEqual(weeks[-1][0], 30)

    def test_shift_month_crosses_years(self) -> None:
        self.assertEqual(shift_month(2026, 12, 1), (2027, 1))
        self.assertEqual(shift_month(2026, 1, -1), (2025, 12))


class DateFieldTest(unittest.TestCase):
    def setUp(self) -> None:
        self.changes = 0
        self.field = DateField(
            hidden_root(self),
            "All dates",
            self.count_change,
            today=date(2026, 11, 29),
        )

    def count_change(self) -> None:
        self.changes += 1

    def test_starts_empty_with_its_placeholder(self) -> None:
        self.assertIsNone(self.field.value)
        self.assertEqual(self.field.button.text, "All dates")

    def test_width_stays_the_same_with_a_date(self) -> None:
        empty = int(self.field.button.cget("width"))
        self.field.set_value(date(2026, 11, 29))
        self.assertEqual(int(self.field.button.cget("width")), empty)

    def test_picking_a_day_sets_the_date(self) -> None:
        popup = self.field.open_calendar()
        popup.pick(15)
        self.assertEqual(self.field.value, date(2026, 11, 15))
        self.assertEqual(self.field.button.text, "15.11.2026")
        self.assertEqual(self.changes, 1)
        self.assertFalse(popup.winfo_exists())

    def test_calendar_moves_between_months(self) -> None:
        popup = self.field.open_calendar()
        popup.next_button.invoke()
        self.assertEqual(popup.title_label.cget("text"), "December 2026")
        popup.previous_button.invoke()
        popup.previous_button.invoke()
        self.assertEqual(popup.title_label.cget("text"), "October 2026")
        popup.pick(3)
        self.assertEqual(self.field.value, date(2026, 10, 3))

    def test_calendar_stays_on_the_screen(self) -> None:
        popup = self.field.open_calendar()
        popup.update_idletasks()
        right = popup.winfo_rootx() + popup.winfo_reqwidth()
        self.assertLessEqual(right, popup.winfo_screenwidth())

    def test_calendar_stands_out_from_the_table(self) -> None:
        # The tables use the surface colour; the calendar must not melt
        # into them.
        popup = self.field.open_calendar()
        self.assertNotEqual(popup.cget("background"), MIDNIGHT.surface)
        self.assertGreaterEqual(int(popup.cget("highlightthickness")), 1)

    def test_clear_empties_the_field(self) -> None:
        self.field.set_value(date(2026, 11, 1))
        popup = self.field.open_calendar()
        popup.clear_button.invoke()
        self.assertIsNone(self.field.value)
        self.assertEqual(self.field.button.text, "All dates")


if __name__ == "__main__":
    unittest.main()
