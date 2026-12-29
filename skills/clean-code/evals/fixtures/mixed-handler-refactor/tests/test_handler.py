import unittest

from app import OrderStore, handle_order


class HandleOrderTests(unittest.TestCase):
    def test_simple_order_without_coupon(self):
        store = OrderStore()
        response = handle_order(
            {
                "customer": "Ada",
                "items": [{"sku": "A1", "quantity": 2, "unit_price": 12.5}],
            },
            store,
        )
        self.assertEqual(response["order_id"], "ORD-0001")
        self.assertEqual(response["subtotal_cents"], 2500)
        self.assertEqual(response["discount_cents"], 0)
        self.assertEqual(response["tax_cents"], 200)
        self.assertEqual(response["shipping_cents"], 500)
        self.assertEqual(response["total_cents"], 3200)
        self.assertEqual(response["summary"], "ORD-0001 | Ada | $32.00")
        self.assertEqual(store.count(), 1)
        self.assertEqual(store.get("ORD-0001")["customer"], "Ada")

    def test_save10_coupon(self):
        store = OrderStore()
        response = handle_order(
            {
                "customer": "  Grace  ",
                "items": [{"sku": "B2", "quantity": 1, "unit_price": 20}],
                "coupon": "save10",
            },
            store,
        )
        self.assertEqual(response["customer"], "Grace")
        self.assertEqual(response["subtotal_cents"], 2000)
        self.assertEqual(response["discount_cents"], 200)
        self.assertEqual(response["tax_cents"], 144)
        self.assertEqual(response["shipping_cents"], 500)
        self.assertEqual(response["total_cents"], 2444)
        self.assertEqual(response["summary"], "ORD-0001 | Grace | $24.44")

    def test_freeship_coupon(self):
        store = OrderStore()
        response = handle_order(
            {
                "customer": "Linus",
                "items": [{"sku": "C3", "quantity": 3, "unit_price": 4.5}],
                "coupon": "FREESHIP",
            },
            store,
        )
        self.assertEqual(response["subtotal_cents"], 1350)
        self.assertEqual(response["discount_cents"], 0)
        self.assertEqual(response["tax_cents"], 108)
        self.assertEqual(response["shipping_cents"], 0)
        self.assertEqual(response["total_cents"], 1458)

    def test_second_order_id_increments(self):
        store = OrderStore()
        payload = {
            "customer": "Ada",
            "items": [{"sku": "A1", "quantity": 1, "unit_price": 1}],
        }
        first = handle_order(payload, store)
        second = handle_order(payload, store)
        self.assertEqual(first["order_id"], "ORD-0001")
        self.assertEqual(second["order_id"], "ORD-0002")
        self.assertEqual(store.count(), 2)

    def test_validation_errors(self):
        store = OrderStore()
        cases = [
            ({}, "customer is required"),
            ({"customer": "Ada", "items": []}, "items must be a non-empty list"),
            (
                {
                    "customer": "Ada",
                    "items": [{"sku": "A1", "quantity": 0, "unit_price": 2}],
                },
                "quantity must be a positive integer",
            ),
            (
                {
                    "customer": "Ada",
                    "items": [{"sku": "A1", "quantity": 1, "unit_price": 0}],
                },
                "unit_price must be positive",
            ),
            (
                {
                    "customer": "Ada",
                    "items": [{"sku": "A1", "quantity": 1, "unit_price": 2}],
                    "coupon": "BOGUS",
                },
                "coupon code is invalid",
            ),
        ]
        for payload, message in cases:
            with self.subTest(message=message):
                with self.assertRaisesRegex(ValueError, f"^{message}$"):
                    handle_order(payload, store)
        self.assertEqual(store.count(), 0)


if __name__ == "__main__":
    unittest.main()
