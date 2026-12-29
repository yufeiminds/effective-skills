import unittest

from app.pagination import page_items


class PaginationTests(unittest.TestCase):
    def test_first_full_page_returns_all_items(self):
        self.assertEqual(page_items([1, 2, 3, 4, 5], 1, 3), [1, 2, 3])

    def test_second_page_returns_next_items(self):
        self.assertEqual(page_items([1, 2, 3, 4, 5], 2, 3), [4, 5])

    def test_last_partial_page(self):
        self.assertEqual(page_items(["a", "b", "c"], 1, 2), ["a", "b"])
        self.assertEqual(page_items(["a", "b", "c"], 2, 2), ["c"])

    def test_page_beyond_end_is_empty(self):
        self.assertEqual(page_items([1, 2, 3], 3, 2), [])

    def test_rejects_non_positive_page_and_size(self):
        with self.assertRaisesRegex(ValueError, "page must be >= 1"):
            page_items([1], 0, 2)
        with self.assertRaisesRegex(ValueError, "page_size must be >= 1"):
            page_items([1], 1, 0)


if __name__ == "__main__":
    unittest.main()
