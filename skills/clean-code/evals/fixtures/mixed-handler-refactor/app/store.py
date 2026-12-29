"""In-memory order persistence."""


class OrderStore:
    def __init__(self):
        self._orders = {}
        self._next_number = 1

    def save(self, order):
        order_id = f"ORD-{self._next_number:04d}"
        self._next_number += 1
        saved = dict(order)
        saved["order_id"] = order_id
        self._orders[order_id] = saved
        return saved

    def get(self, order_id):
        return self._orders.get(order_id)

    def count(self):
        return len(self._orders)
