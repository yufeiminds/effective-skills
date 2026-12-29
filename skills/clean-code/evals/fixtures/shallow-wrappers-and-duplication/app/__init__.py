"""Public package exports for invoice-kit."""

from .formatters import (
    format_amount_usd,
    format_date_iso,
    format_label,
    iso_weekday,
    normalize_currency,
    slugify_text,
)
from .invoice import (
    _fmt_amount,
    _fmt_date,
    build_invoice_line,
    invoice_total,
    pad_invoice_id,
)
from .report import (
    clamp_summary,
    render_summary,
    report_footer,
    report_header,
)
from .shipping import (
    format_shipping_line,
    parse_carrier_code,
    shipping_total,
)
from .wrappers import (
    build_invoice,
    format_amount,
    format_date,
    render,
)
from .passthrough import legacy_format_amount
from .legacy import legacy_format_date

__all__ = [
    "build_invoice",
    "build_invoice_line",
    "clamp_summary",
    "format_amount",
    "format_amount_usd",
    "format_date",
    "format_date_iso",
    "format_label",
    "format_shipping_line",
    "invoice_total",
    "iso_weekday",
    "legacy_format_amount",
    "legacy_format_date",
    "normalize_currency",
    "pad_invoice_id",
    "parse_carrier_code",
    "render",
    "render_summary",
    "report_footer",
    "report_header",
    "shipping_total",
    "slugify_text",
]
