"""Legacy compatibility shim."""

from .formatting import format_date


def legacy_format_date(value):
    return format_date(value)
