"""Retry helpers for the billing worker."""

RETRY_MESSAGE = "Request recieved, retrying shortly."


def should_retry(status_code: int) -> bool:
    """Return True when a request should be retried."""
    return status_code >= 500
