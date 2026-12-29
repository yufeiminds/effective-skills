"""Order intake handler."""


def handle_order(payload, store):
    if not isinstance(payload, dict):
        raise ValueError("customer is required")
    customer = payload.get("customer")
    if not isinstance(customer, str) or not customer.strip():
        raise ValueError("customer is required")
    customer = customer.strip()

    items = payload.get("items")
    if not isinstance(items, list) or not items:
        raise ValueError("items must be a non-empty list")

    normalized_items = []
    subtotal_cents = 0
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("items must be a non-empty list")
        sku = item.get("sku")
        quantity = item.get("quantity")
        unit_price = item.get("unit_price")
        if (
            not isinstance(quantity, int)
            or isinstance(quantity, bool)
            or quantity <= 0
        ):
            raise ValueError("quantity must be a positive integer")
        if (
            not isinstance(unit_price, (int, float))
            or isinstance(unit_price, bool)
            or unit_price <= 0
        ):
            raise ValueError("unit_price must be positive")
        unit_price_cents = int(round(float(unit_price) * 100))
        subtotal_cents += unit_price_cents * quantity
        normalized_items.append(
            {
                "sku": str(sku or ""),
                "quantity": quantity,
                "unit_price_cents": unit_price_cents,
            }
        )

    coupon = payload.get("coupon")
    discount_cents = 0
    normalized_coupon = ""
    if coupon is not None:
        normalized_coupon = str(coupon).strip().upper()
        if normalized_coupon == "SAVE10":
            discount_cents = int(round(subtotal_cents * 0.10))
        elif normalized_coupon == "FREESHIP":
            discount_cents = 0
        else:
            raise ValueError("coupon code is invalid")

    discounted_cents = subtotal_cents - discount_cents
    tax_cents = int(round(discounted_cents * 0.08))
    if normalized_coupon == "FREESHIP":
        shipping_cents = 0
    else:
        shipping_cents = 500
    total_cents = discounted_cents + tax_cents + shipping_cents

    order = {
        "customer": customer,
        "items": normalized_items,
        "coupon": normalized_coupon,
        "subtotal_cents": subtotal_cents,
        "discount_cents": discount_cents,
        "tax_cents": tax_cents,
        "shipping_cents": shipping_cents,
        "total_cents": total_cents,
    }
    saved = store.save(order)
    order_id = saved["order_id"]
    summary = f"{order_id} | {customer} | ${total_cents / 100:,.2f}"
    return {
        "order_id": order_id,
        "customer": customer,
        "subtotal_cents": subtotal_cents,
        "discount_cents": discount_cents,
        "tax_cents": tax_cents,
        "shipping_cents": shipping_cents,
        "total_cents": total_cents,
        "summary": summary,
    }
