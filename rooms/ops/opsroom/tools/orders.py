"""orders - customer orders

orders list     orders that are not done yet, and how many are done
"""

from __future__ import annotations

from .base import call, only, quiet_pipe, words

ALIASES = {word: "list" for word in ("list", "status", "show", "ls")}


def main() -> None:
    words(__doc__, ALIASES)
    orders = call(only("till"), "GET", "/orders")["orders"]
    waiting = [one for one in orders if one["state"] != "done"]
    print(f"{len(orders) - len(waiting)} done, {len(waiting)} waiting")
    for one in waiting[:15]:
        print(f"  order {one['id']}: {one['qty']} of {one['sku']}")


if __name__ == "__main__":
    quiet_pipe(main)
