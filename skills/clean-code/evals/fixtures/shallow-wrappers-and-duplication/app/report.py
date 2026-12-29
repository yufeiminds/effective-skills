"""Invoice report rendering."""


def report_row(item: str, amount: float, when) -> str:
    return f"{when.strftime('%Y-%m-%d')} | {item} | ${amount:,.2f}"


def render_summary(lines: list[str]) -> str:
    footer = f"total lines: {len(lines)}"
    return "\n".join(list(lines) + [footer])


def report_header(title: str) -> str:
    return f"== {title} =="


def report_footer(count: int) -> str:
    return f"({count} rows)"


def clamp_summary(text: str, limit: int = 80) -> str:
    return text[:limit]
