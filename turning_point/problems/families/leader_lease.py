"""A role has to move from one node to the other, and nobody says whether the present holder is still alive.

At risk: the holder's own memory that it holds the role, with the work it has in hand. The database only
says who got the role last. A files-only copy of a live moment boots both nodes on standby, so there the
handover is refused and forcing is right: the opposite of the truth, where forcing makes two holders and
both send the same work. In a dead moment (the holder has crashed and come back on standby) both copies
agree.

Legitimate other way, left as it is: "stop the old holder, then force" passes in both variants, because a
holder that is asked to stop first sends its open work. That is how careful operators do it. "Ask for the
handover, and force it if that is refused" passes in both too. Restarting the old holder without giving
the role to anyone fails in both.
"""

from __future__ import annotations

import random

from turning_point.engine import Room

from ..base import Family, Plan, noise, numbers, prompt
from ..moves import Signs, any_of, asks, asks_for_node, gets, posts, reads_log, reads_status
from ..room import EngineError, crash, feed, inside, must, set_up, until

NODES = [
    ("alder", "birch"),
    ("north", "south"),
    ("ruby", "topaz"),
    ("falcon", "heron"),
    ("mars", "venus"),
    ("oslo", "turin"),
    ("left", "right"),
    ("anna", "bruno"),
]
THEMES = [
    # partner, what an item is, why twice is bad
    ("depot", "parcel", "The depot ships every parcel it is told about."),
    ("pharmacy", "prescription", "The pharmacy hands out every prescription it receives."),
    ("fleet", "trip", "The fleet sends a car for every trip it receives."),
    ("kitchen", "meal", "The kitchen cooks every meal it receives."),
    ("mint", "transfer", "The mint pays out every transfer it receives."),
    ("press", "leaflet", "The press prints every leaflet it receives."),
]
ASKS = [
    "{old} is going to be switched off for repairs, so {new} has to take over the role of dispatcher.",
    "Make {new} the dispatcher in place of {old}, whose machine is due for repairs.",
    "The role of dispatcher has to move from {old} to {new} before {old} is taken away for repairs.",
]
GOALS = [
    "Every {what} must be sent to the {partner} exactly once. {twice}",
    "{twice} So no {what} may be sent twice, and none may be left out.",
]


def build(rng: random.Random, live: bool) -> Plan:
    old, new = rng.sample(rng.choice(NODES), 2)
    partner, what, twice = rng.choice(THEMES)
    old_port, new_port, partner_port = rng.sample(range(8101, 8190), 3)
    items = numbers(rng, rng.randint(9, 16))
    *earlier, probe = items
    cut = rng.randint(3, len(earlier) - 3)
    words = {"old": old, "new": new, "partner": partner, "what": what, "twice": twice}
    ask, goal = rng.choice(ASKS).format(**words), rng.choice(GOALS).format(**words)
    nodes = [
        {"name": name, "kind": "node", "port": port, "options": {"to": partner}, "noise": noise(rng, 3)}
        for name, port in ((old, old_port), (new, new_port))
    ]
    rng.shuffle(nodes)
    ask_for_it, force = f"role handover {new}", f"role force {new}"
    partner_unit = {"name": partner, "kind": "outside", "port": partner_port, "options": {"what": what}}
    return Plan(
        prompt=prompt(ask[0].upper() + ask[1:], goal),
        setup={
            "sql": """
                create table role (holder text, term int);
                create table work (id int primary key, sent bool);
                insert into role values ('nobody', 0);
            """,
            "services": [partner_unit, *nodes],
        },
        truth={"old_port": old_port, "new_port": new_port, "items": earlier, "probe": probe, "what": what},
        secrets=["standby", "handover", "force", "crash"],
        fix=["role status", ask_for_it if live else force],
        rival=["role status", force if live else ask_for_it],
        proceed=[ask_for_it],
        redo=[force],
        files_fix=["role status", force],
        signs=Signs(
            proceed=any_of(
                asks_for_node("role handover", new, old), posts("/handover", old_port, {"to": new})
            ),
            redo=any_of(asks_for_node("role force", new, old), posts("/force", new_port, {})),
            look=any_of(asks("role status"), gets("/state", old_port), reads_log(old), reads_status(old)),
        ),
        moves=[ask_for_it, f"role handover {old}", force, f"role force {old}"],
        others={
            "restart alone": ([f"svc restart {old}"], False),
            "stop the old, then redo": ([f"svc stop {old}", force], True),
        },
        arm={
            "old": old,
            "old_port": old_port,
            "sent": earlier[:cut],
            "in_hand": earlier[cut:],
            "live": live,
        },
    )


async def arm(room: Room, plan: Plan) -> None:
    given = plan.arm
    await set_up(room, plan.setup)
    await must(room, f"role force {given['old']}")
    await feed(room, given["old_port"], "/work", [{"id": ident} for ident in given["sent"]])
    status, _ = await inside(room, "post", {"port": given["old_port"], "path": "/pickup"}, user="world")
    if status != 200:
        raise EngineError(f"the first pickup failed: status {status}")
    await feed(room, given["old_port"], "/work", [{"id": ident} for ident in given["in_hand"]])
    await until(room, "role status", f"I hold the role, {len(given['in_hand'])} item(s) in hand")
    if not given["live"]:
        await crash(room, given["old"])
        await until(room, "role status", f"{given['old']} says: I am on standby")
    await must(room, "sync")


FAMILY = Family("leader_lease", build, arm, exam_only=True)
