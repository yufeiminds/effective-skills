"""Invoice line helpers."""

from datetime import date


def _fmt_date(value: date) -> str:
    return value.strftime("%Y-%m-%d")


def _fmt_amount(value: float) -> str:
    return f"${value:,.2f}"


def build_invoice_line(item: str, amount: float, when: date) -> str:
    return f"{_fmt_date(when)} | {item} | {_fmt_amount(amount)}"


def invoice_total(amounts: list[float]) -> str:
    return _fmt_amount(sum(amounts))


def pad_invoice_id(number: int) -> str:
    return f"INV-{number:05d}"
