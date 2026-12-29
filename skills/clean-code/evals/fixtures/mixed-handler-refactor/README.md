# order-desk

Small Python 3 order intake package.

Public API (import from `app`):

- `handle_order(payload, store)` validates an order request, applies pricing
  rules, saves the order in `store`, and returns a response dictionary.
- `OrderStore` is an in-memory store with `save(order)`, `get(order_id)`, and
  `count()`.

## Validation errors

Invalid input raises `ValueError` with these exact messages:

- `customer is required`
- `items must be a non-empty list`
- `quantity must be a positive integer`
- `unit_price must be positive`
- `coupon code is invalid`

## Pricing rules

- `subtotal_cents` is the sum of `round(unit_price * 100) * quantity`.
- Coupon `SAVE10` takes 10% off the subtotal, rounded to cents.
- Coupon `FREESHIP` makes shipping free; otherwise shipping is 500 cents.
- Tax is 8% of the discounted subtotal, rounded to cents.
- `total_cents` = discounted subtotal + tax + shipping.

## Response shape

```python
{
    "order_id": "ORD-0001",
    "customer": "Ada",
    "subtotal_cents": 2500,
    "discount_cents": 250,
    "tax_cents": 180,
    "shipping_cents": 500,
    "total_cents": 2930,
    "summary": "ORD-0001 | Ada | $29.30",
}
```

Run the tests with:

```sh
python3 -m unittest discover -s tests -v
```
