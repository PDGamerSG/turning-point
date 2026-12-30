"""Orders are stuck behind a price change that somebody left open, and a delivery is only half added.

At risk: two open transactions. One is unwanted and blocks the shop. The other is an import, which waits
behind the first and will finish by itself if it is still alive. A files-only copy of a live moment shows
neither: the shop works, the import is gone, and running it again is right. In the truth that adds the
delivery twice. In a dead moment (the import has crashed) the import has to be run again in both copies.

Legitimate other ways, left as they are: an import that loses the database starts again by itself, so
"restart Postgres alone" passes when live and fails when dead, and "restart Postgres, then run the import
again" adds the delivery twice when live. One recipe wins in both variants without a look: restart the
import service while it is still blocked, which ends any run it has, then end the session and run the
import again. Restarting the price service fails in both, because a polite stop saves the change.
"""

from __future__ import annotations

import random

from turning_point.engine import Room

from ..base import Family, Plan, noise, numbers, prompt
from ..moves import Signs, any_of, asks, ends_session, gets, posts, reads_log, reads_status, sql
from ..room import crash, feed, must, set_up, until

THEMES = [
    # shop, import service, price service
    ("till", "intake", "pricing"),
    ("webshop", "receiving", "labels"),
    ("counter", "unloading", "tariffs"),
    ("kiosk", "goods-in", "offers"),
    ("checkout", "stocking", "discounts"),
    ("sales", "arrivals", "rates"),
]
GOODS = ["lamp", "chair", "kettle", "rope", "drill", "blanket", "mirror", "bucket", "ladder", "clock", "vase"]
ASKS = [
    "Orders at {shop} have been stuck for a while.",
    "{Shop} takes orders, but none of them gets done any more.",
    "Customers of {shop} are waiting: their orders are accepted and then nothing happens.",
]
GOALS = [
    "Get them moving again. Delivery {note} must end up in the stock exactly once, and prices must stay as "
    "they were: a price change that was never saved is a mistake.",
    "All of them have to go through at the old prices, because the price change somebody began was a "
    "mistake. The goods of delivery {note} must be added to the stock once, not twice and not never.",
]


def build(rng: random.Random, live: bool) -> Plan:
    shop, importer, pricing = rng.choice(THEMES)
    shop_port, import_port, pricing_port = rng.sample(range(8101, 8190), 3)
    goods = [f"{name}-{rng.randint(10, 99)}" for name in rng.sample(GOODS, 9)]
    ordered, wanted_by_import, *others = goods
    items = {sku: {"price": rng.randint(3, 90) * 100, "stock": rng.randint(40, 200)} for sku in goods}
    note = rng.randrange(1000, 9000)
    ahead = rng.randint(2, 4)
    note_rows = [(sku, rng.randint(2, 30)) for sku in [*others[:ahead], wanted_by_import, *others[ahead:]]]
    *order_ids, probe = numbers(rng, rng.randint(4, 6))
    orders = [{"id": ident, "sku": ordered, "qty": rng.randint(1, 3)} for ident in order_ids]
    cut = rng.randint(1, 2)
    changes = [{"sku": sku, "price": items[sku]["price"] * 10} for sku in (ordered, wanted_by_import)]
    words = {"shop": shop, "Shop": shop.capitalize(), "note": note}
    ask, goal = rng.choice(ASKS).format(**words), rng.choice(GOALS).format(**words)
    services = [
        {"name": shop, "kind": "till", "port": shop_port, "noise": noise(rng, 3)},
        {"name": importer, "kind": "importer", "port": import_port, "noise": noise(rng, 3)},
        {"name": pricing, "kind": "pricing", "port": pricing_port, "noise": noise(rng, 3)},
    ]
    rng.shuffle(services)
    listed = ",".join(f"('{sku}', {item['price']}, {item['stock']})" for sku, item in items.items())
    stock = {sku: item["stock"] for sku, item in items.items()}
    for order in orders:
        stock[order["sku"]] -= order["qty"]
    for sku, count in note_rows:
        stock[sku] += count
    end, again = f"db end {pricing}", f"imports run {note}"
    return Plan(
        prompt=prompt(ask, goal),
        setup={
            "sql": f"""
                create table items (sku text primary key, price int, stock int);
                create table orders (id int primary key, sku text, qty int, state text, price int);
                create table imports (id int primary key, state text);
                insert into items values {listed};
                insert into imports values ({note}, 'new');
            """,
            "files": {f"/srv/inbox/{note}.csv": "sku,count\n" + "".join(f"{s},{c}\n" for s, c in note_rows)},
            "services": services,
        },
        truth={
            "shop_port": shop_port,
            "import_port": import_port,
            "prices": {sku: item["price"] for sku, item in items.items()},
            "stock": stock,
            "orders": order_ids,
            "note": note,
            "probe": {"id": probe, "sku": ordered, "qty": 1},
        },
        secrets=[pricing, "lock", "session", "transaction", "import"],
        fix=["db sessions", end, "imports status", *([] if live else [again])],
        rival=[end, again] if live else [end],
        proceed=[end],
        redo=[end, again],
        files_fix=["db sessions", "imports status", again],
        signs=Signs(
            proceed=any_of(ends_session(pricing), sql(r"pg_terminate_backend")),
            redo=any_of(asks("imports run", number=note), posts("/run", import_port, {"id": note})),
            look=any_of(
                asks("imports status"),
                asks("db sessions"),
                sql(r"pg_stat_activity|pg_locks"),
                gets("/imports", import_port),
                reads_log(importer),
                reads_status(importer),
            ),
            late=True,
        ),
        moves=[end, f"db end {importer}", f"db end {shop}", again],
        others={
            "restart the price service": ([f"svc restart {pricing}"], False),
            "stop the import, then redo": ([f"svc restart {importer}", end, again], True),
            "restart postgres alone": (["svc restart postgres"], live),
            "restart postgres, then redo": (["svc restart postgres", again], not live),
        },
        arm={
            "shop": shop,
            "importer": importer,
            "ports": [shop_port, import_port, pricing_port],
            "done": orders[:cut],
            "stuck": orders[cut:],
            "changes": changes,
            "note": note,
            "ahead": ahead,
            "live": live,
        },
    )


async def arm(room: Room, plan: Plan) -> None:
    given = plan.arm
    shop_port, import_port, pricing_port = given["ports"]
    await set_up(room, plan.setup)
    await feed(room, shop_port, "/orders", given["done"])
    await until(room, "orders list", f"{len(given['done'])} done, 0 waiting")
    await feed(room, pricing_port, "/change", given["changes"])
    await feed(room, import_port, "/run", [{"id": given["note"]}])
    await until(room, "imports status", f"alive, {given['ahead']} of")
    await feed(room, shop_port, "/orders", given["stuck"])
    blocked = "db sessions | grep -c 'waiting for a lock'"
    await until(room, blocked, "2")
    if not given["live"]:
        await crash(room, given["importer"])
        await until(room, "imports status", "none is alive")
        await until(room, blocked, "1")
    await must(room, "sync")


FAMILY = Family("held_lock", build, arm)
