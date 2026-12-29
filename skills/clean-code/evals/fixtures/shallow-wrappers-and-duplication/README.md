# invoice-kit

Small Python 3 package used by the billing team to format invoice and shipping
lines.

Public API (import from `app`):

- `format_date(value)` -> ISO `YYYY-MM-DD` string for a `datetime.date`
- `format_amount(value)` -> USD string such as `$1,234.50`
- `build_invoice_line(item, amount, when)` -> text line for an invoice
- `format_shipping_line(carrier, amount, when)` -> text line for shipping
- `render_summary(lines)` -> multi-line summary with a total-lines footer

Run the tests with:

```sh
python3 -m unittest discover -s tests -v
```
