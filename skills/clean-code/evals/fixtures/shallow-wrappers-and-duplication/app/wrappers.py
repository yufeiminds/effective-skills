"""Convenience forwarding helpers."""

from .formatters import format_amount_usd, format_date_iso
from .invoice import build_invoice_line
from .report import render_summary


def format_date(value):
    return format_date_iso(value)


def format_amount(value):
    return format_amount_usd(value)


def build_invoice(item, amount, when):
    return build_invoice_line(item, amount, when)


def render(lines):
    return render_summary(lines)
