"""Shipping line formatting."""

from datetime import date


def format_shipping_line(carrier: str, amount: float, when: date) -> str:
    return f"{when.strftime('%Y-%m-%d')} | {carrier} | ${amount:,.2f}"


def shipping_total(amounts: list[float]) -> float:
    return sum(amounts)


def parse_carrier_code(text: str) -> str:
    return text.strip().upper()[:12]
