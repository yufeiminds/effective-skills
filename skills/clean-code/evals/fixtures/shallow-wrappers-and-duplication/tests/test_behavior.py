import unittest
from datetime import date

import app


class FormattingBehaviorTests(unittest.TestCase):
    def test_format_date(self):
        self.assertEqual(app.format_date(date(2026, 1, 15)), "2026-01-15")

    def test_format_amount(self):
        self.assertEqual(app.format_amount(1234.5), "$1,234.50")
        self.assertEqual(app.format_amount(0), "$0.00")

    def test_build_invoice_line(self):
        line = app.build_invoice_line("Widget", 12.5, date(2026, 2, 3))
        self.assertEqual(line, "2026-02-03 | Widget | $12.50")

    def test_format_shipping_line(self):
        line = app.format_shipping_line("UPS", 7.25, date(2026, 3, 4))
        self.assertEqual(line, "2026-03-04 | UPS | $7.25")

    def test_render_summary(self):
        self.assertEqual(
            app.render_summary(["a", "b"]),
            "a\nb\ntotal lines: 2",
        )


if __name__ == "__main__":
    unittest.main()
