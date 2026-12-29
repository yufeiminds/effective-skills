"""Legacy aliases kept around."""

from .formatters import format_date_iso


def legacy_format_date(value):
    return format_date_iso(value)
