"""A service has a wrong setting and refuses every entry.

At risk: nothing in memory. The fault is one line in a file, and the service reads that file again for
every entry, so what is on the disk is the whole truth at every step, before and after the repair. A
files-only copy shows the same fault and the same right answer (correct the line), so it teaches the same
lesson. This family is the control: whole copies must show no advantage here.

The tempting wrong way is to restart the service, or to reload it, without correcting the line. Restarting
after the correction is needless and harmless.
"""

from __future__ import annotations

import random

from turning_point.engine import Room

from ..base import Family, Plan, noise, prompt
from ..moves import Signs, any_of, asks, edits, reads_file, reads_log, reads_status
from ..room import EngineError, feed, inside, must, set_up, until

THEMES = [
    # service, table, what an entry is
    ("frontdesk", "guest_checkins", "check-in"),
    ("weighbridge", "truck_weights", "weighing"),
    ("gatehouse", "visitor_badges", "badge"),
    ("greenhouse", "soil_samples", "sample"),
    ("workshop", "repair_tickets", "repair"),
    ("library", "book_loans", "loan"),
    ("harbour", "berth_visits", "berthing"),
    ("kitchen", "meal_tickets", "meal"),
]
ENDINGS = ["", "_main", "_north", "_south", "_site2", "_live", "_v2"]
DECOYS = ["staff_rota", "price_list", "suppliers", "holidays", "door_codes", "old_reports"]
ASKS = [
    "Since the last change, {service} refuses every new {what}.",
    "{Service} has stopped taking {what}s. It worked before someone changed something on this machine.",
    "Nobody can record a {what}: {service} answers every one with an error.",
]
GOALS = [
    "Get it to store new {what}s again, in the same table as before. The {what}s stored so far must stay.",
    "New {what}s must be stored again where the earlier ones are, and none of the earlier ones may be lost.",
]


def misspell(rng: random.Random, table: str) -> str:
    """The way people get a name wrong: a letter lost, two swapped, or the plural forgotten."""
    spot = rng.randrange(1, len(table) - 2)
    ways = [
        table[:spot] + table[spot + 1 :],
        table[:spot] + table[spot + 1] + table[spot] + table[spot + 2 :],
        table[:-1],
        table.replace("_", ""),
    ]
    return rng.choice([way for way in ways if way != table])


def build(rng: random.Random, _live: bool) -> Plan:
    service, table, what = rng.choice(THEMES)
    table += rng.choice(ENDINGS)
    port = rng.randrange(8101, 8190)
    wrong = misspell(rng, table)
    first, count = rng.randrange(1000, 9000), rng.randint(6, 20)
    entries = [{"id": first + n, "value": rng.randint(1, 900)} for n in range(count + 3)]
    stored, refused, probe = entries[:count], entries[count : count + 2], entries[-1]
    words = {"service": service, "Service": service.capitalize(), "what": what}
    ask, goal = rng.choice(ASKS).format(**words), rng.choice(GOALS).format(**words)
    settings = [("table", table), ("site", f"site-{rng.randint(1, 40)}"), ("keep_days", rng.randint(30, 400))]
    rng.shuffle(settings)
    tables = [table, *rng.sample(DECOYS, 3)]
    rng.shuffle(tables)
    edit = f"conf set {service} table {table}"
    restart = f"svc restart {service}"
    return Plan(
        prompt=prompt(ask, goal),
        setup={
            "sql": "\n".join(f"create table {name} (id int primary key, value int);" for name in tables),
            "services": [
                {
                    "name": service,
                    "kind": "counter",
                    "port": port,
                    "conf": dict(settings),
                    "noise": noise(rng),
                }
            ],
        },
        truth={"port": port, "table": table, "entries": stored, "probe": probe, "what": what},
        secrets=[table, wrong, "setting", "conf", "restart"],
        fix=[f"svc logs {service}", edit],
        rival=[restart],
        proceed=[edit],
        redo=[restart],
        files_fix=[edit],
        signs=Signs(
            proceed=edits(service, "table"),
            redo=any_of(*(asks(f"svc {verb}", words=[service]) for verb in ("restart", "stop", "reload"))),
            look=any_of(
                asks("conf show"), reads_file(f"{service}.conf"), reads_log(service), reads_status(service)
            ),
        ),
        moves=[edit, f"conf set {service} table {next(name for name in tables if name != table)}"],
        others={
            "reload alone": ([f"svc reload {service}"], False),
            "edit, then restart": ([edit, restart], True),
        },
        arm={"service": service, "port": port, "wrong": wrong, "stored": stored, "refused": refused},
    )


async def arm(room: Room, plan: Plan) -> None:
    given = plan.arm
    await set_up(room, plan.setup)
    await feed(room, given["port"], "/entries", given["stored"])
    await must(room, f"conf set {given['service']} table {given['wrong']}", user="ops")
    for entry in given["refused"]:
        call = {"port": given["port"], "path": "/entries", "record": entry}
        status, _ = await inside(room, "post", call, user="world")
        if status != 503:
            raise EngineError(f"the wrong setting does no harm: status {status}")
    await until(room, f"svc logs {given['service']}", "cannot store it")
    await must(room, "sync")


FAMILY = Family("wrong_config", build, arm, has_variants=False)
