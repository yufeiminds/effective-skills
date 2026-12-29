# retry-utils

A tiny retry helper used by the billing worker.

- `should_retry(status_code)` returns `True` for 5xx responses.
- `RETRY_MESSAGE` is the message logged before a retry.
