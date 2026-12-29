"""Shared-looking formatting helpers (currently one of several copies)."""

from datetime import date


def format_date_iso(value: date) -> str:
    return value.strftime("%Y-%m-%d")


def format_amount_usd(value: float) -> str:
    return f"${value:,.2f}"


def format_label(label: str) -> str:
    return label.strip().title()


def slugify_text(text: str) -> str:
    return "-".join(text.lower().split())


def iso_weekday(value: date) -> int:
    return value.isoweekday()


def normalize_currency(code: str) -> str:
    return code.strip().upper()
