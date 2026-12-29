"""Page slicing helpers."""


def page_items(items, page, page_size):
    """Return the items for a 1-based page."""
    if page < 1:
        raise ValueError("page must be >= 1")
    if page_size < 1:
        raise ValueError("page_size must be >= 1")
    start = (page - 1) * page_size
    end = start + page_size - 1
    return list(items[start:end])
