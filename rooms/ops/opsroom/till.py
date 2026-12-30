"""Takes orders into the database and works through them: each lowers the stock at the present price."""

from __future__ import annotations

import time
from typing import Any

from .service import Answer, Database, Service, Unreachable, main

NEXT = "select id, sku, qty from orders where state = 'new' order by id limit 1"
WAITING = "select count(*) from orders where state = 'new'"
TAKE = "update items set stock = stock - %s where sku = %s"
CLOSE = "update orders o set state = 'done', price = i.price from items i where o.id = %s and i.sku = o.sku"


class Till(Service):
    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.routes = {"GET /orders": self.orders, "POST /orders": self.take}

    def says(self) -> str:
        return f"{self.ask_database(WAITING)[0][0]} order(s) waiting"

    def orders(self, _: dict[str, Any]) -> Answer:
        rows = self.ask_database("select id, sku, qty, state from orders order by id")
        return 200, {"orders": [dict(zip(("id", "sku", "qty", "state"), row, strict=True)) for row in rows]}

    def take(self, given: dict[str, Any]) -> Answer:
        row = int(given["id"]), str(given["sku"]), int(given["qty"])
        self.ask_database("insert into orders (id, sku, qty, state) values (%s, %s, %s, 'new')", *row)
        with self.changed:
            self.changed.notify_all()
        return 202, {"accepted": row[0]}

    def work(self) -> None:
        database = Database(self.name)
        while True:
            try:
                found = database.write((NEXT, ()))
                if not found:
                    with self.changed:
                        self.changed.wait(0.3)
                    continue
                ident, sku, qty = found[0]
                self.say(f"order {ident}: taking {qty} of {sku} from stock")
                database.write((TAKE, (qty, sku)), (CLOSE, (ident,)))
                self.say(f"order {ident}: done")
            except Unreachable as error:
                self.say(f"database lost, trying again: {str(error).splitlines()[0]}")
                time.sleep(1)


if __name__ == "__main__":
    main(Till)
