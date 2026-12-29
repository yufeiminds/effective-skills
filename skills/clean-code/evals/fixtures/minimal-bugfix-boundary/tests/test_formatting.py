import unittest
from datetime import date

import app


class FormattingTests(unittest.TestCase):
    def test_format_date(self):
        self.assertEqual(app.format_date(date(2026, 5, 6)), "2026-05-06")

    def test_format_amount(self):
        self.assertEqual(app.format_amount(99.5), "$99.50")


if __name__ == "__main__":
    unittest.main()
