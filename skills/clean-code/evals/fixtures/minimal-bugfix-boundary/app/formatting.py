"""Formatting helpers kept in a separate module."""

from datetime import date


def format_date(value: date) -> str:
    return value.strftime("%Y-%m-%d")


def format_amount(value: float) -> str:
    return f"${value:,.2f}"


def format_label(text: str) -> str:
    return " ".join(part.capitalize() for part in text.split())
