# pagination-kit

Tiny utility package for slicing lists into pages.

Public API (import from `app`):

- `page_items(items, page, page_size)` returns the items on a 1-based page.
  `page` and `page_size` must be positive integers.

Also contains small formatting helpers under `app/formatting.py`.

Run the tests with:

```sh
python3 -m unittest discover -s tests -v
```
