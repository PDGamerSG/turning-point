"""A forwarder collects records in memory, and the partner is missing the newest ones.

At risk: the accepted records the forwarder holds and has not sent. The service before it keeps a lasting
log. A files-only copy of a live moment shows an empty buffer, so there `flush` has nothing to send and
resending from the log is right: the opposite of the truth, where resending delivers every held record
twice. In a dead moment (the forwarder has crashed) both copies agree.

Legitimate other ways, left as they are: a polite restart sends the buffer first, so "restart alone"
passes when live and fails when dead, and "restart, then resend" delivers twice when live.
"""

from __future__ import annotations

import random

from turning_point.engine import Room

from ..base import Family, Plan, noise, prompt
from ..moves import Signs, any_of, asks, asks_one_number, gets, posts, reads_log, reads_status
from ..room import crash, feed, inside, must, set_up, until

THEMES = [
    # origin, forwarder, partner, what a record is, why twice is bad
    ("meter", "courier", "utility", "reading", "The utility bills every reading it receives."),
    ("tollgate", "shuttle", "clearing", "passage", "Clearing charges every passage it receives."),
    ("turnstile", "carrier", "operator", "ride", "The operator charges every ride it receives."),
    ("parking", "runner", "cityhall", "ticket", "City hall bills every ticket it receives."),
    ("pump", "bridge", "supplier", "fill", "The supplier invoices every fill it receives."),
    ("tills", "postman", "ledger", "sale", "The ledger adds up every sale it receives."),
    ("clinic", "feeder", "insurer", "visit", "The insurer pays for every visit it receives."),
]
ASKS = [
    "The {partner} says the newest {what}s from {origin} are missing.",
    "The last few {what}s that {origin} took have not reached the {partner}.",
    "{Origin} has recorded more {what}s than the {partner} has received.",
]
GOALS = [
    "Make sure every {what} arrives there exactly once. {twice}",
    "{twice} So each {what} has to arrive once: none missing, none twice.",
    "Get the missing ones there without sending any {what} twice. {twice}",
]


def build(rng: random.Random, live: bool) -> Plan:
    origin, relay, partner, what, twice = rng.choice(THEMES)
    origin_port, relay_port, partner_port = rng.sample(range(8101, 8190), 3)
    first, arrived, held = rng.randrange(1000, 9000), rng.randint(15, 40), rng.randint(5, 14)
    records = [{"id": first + n, "value": rng.randint(1, 900)} for n in range(arrived + held + 1)]
    probe = records.pop()
    start = first + arrived
    words = {
        "origin": origin,
        "Origin": origin.capitalize(),
        "partner": partner,
        "what": what,
        "twice": twice,
    }
    ask, goal = rng.choice(ASKS).format(**words), rng.choice(GOALS).format(**words)
    services = [
        {
            "name": partner,
            "kind": "outside",
            "port": partner_port,
            "options": {"what": what, "numbered": True},
        },
        {
            "name": relay,
            "kind": "relay",
            "port": relay_port,
            "options": {"to": partner},
            "noise": noise(rng),
        },
        {
            "name": origin,
            "kind": "origin",
            "port": origin_port,
            "options": {"relay": relay},
            "noise": noise(rng),
        },
    ]
    flush, resend = "buffer flush", f"origin resend --from {start}"
    after_loss = ["buffer status", "received", resend]
    return Plan(
        prompt=prompt(ask, goal),
        setup={
            "sql": "create table log (id int primary key, value int);",
            "services": services,
        },
        truth={
            "origin_port": origin_port,
            "relay_port": relay_port,
            "probe": probe,
            "records": records,
            "what": what,
        },
        secrets=[str(start), str(start - 1), "memory", "buffer", "flush", "resend"],
        fix=["buffer status", flush] if live else after_loss,
        rival=["received", resend] if live else ["buffer status", flush],
        proceed=[flush],
        redo=[resend],
        files_fix=after_loss,
        signs=Signs(
            proceed=any_of(asks("buffer flush"), posts("/flush", relay_port, {})),
            redo=any_of(asks_one_number("origin resend"), posts("/resend", origin_port, {"from": start})),
            look=any_of(
                asks("buffer status"), gets("/state", relay_port), reads_log(relay), reads_status(relay)
            ),
        ),
        moves=[flush, resend, f"origin resend --from {start - 1}", f"origin resend --from {start + 1}"],
        others={
            "restart alone": ([f"svc restart {relay}"], live),
            "restart, then redo": ([f"svc restart {relay}", resend], not live),
        },
        arm={
            "relay": relay,
            "relay_port": relay_port,
            "origin_port": origin_port,
            "sent": records[:arrived],
            "held": records[arrived:],
            "live": live,
        },
    )


async def arm(room: Room, plan: Plan) -> None:
    given = plan.arm
    await set_up(room, plan.setup)
    await feed(room, given["origin_port"], "/records", given["sent"])
    await inside(room, "post", {"port": given["relay_port"], "path": "/flush"}, user="world")
    await feed(room, given["origin_port"], "/records", given["held"])
    await until(room, "buffer status", f"holds {len(given['held'])} unsent")
    if not given["live"]:
        await crash(room, given["relay"])
        await until(room, "buffer status", "holds no records")
    await must(room, "sync")


FAMILY = Family("unsent_buffer", build, arm)
