"""A mailing waits for its sign-off, and nobody says whether anyone is still waiting to send it.

At risk: the crew that stands by in the mailroom's memory. The sign-off is only a record in the database,
kept by another service, so giving it succeeds in the same words whether or not a crew is there. A
files-only copy of a live moment has no crew: there a new one is needed, which in the truth sends the
mailing twice. In a dead moment (the mailroom has crashed) both copies agree.

This family cannot be solved without looking. A polite stop writes the crews down and the next start takes
them up, so stopping first does not clear the way for a new crew, and nothing is refused that could serve
as a sign. There is no command to dismiss a crew; with one, "dismiss, then launch" would win in both
variants. Looking after the sign-off, at whether the mailing has arrived, is as good as looking before it.
"""

from __future__ import annotations

import random

from turning_point.engine import Room

from ..base import Family, Plan, noise, numbers, prompt
from ..moves import Signs, any_of, asks, gets, posts, reads_log, reads_status
from ..room import crash, feed, must, set_up, until

THEMES = [
    # mailroom, sign-off keeper, partner, title of a mailing, why twice is bad
    (
        "mailroom",
        "frontoffice",
        "posthouse",
        "notice {n}",
        "The post house delivers every mailing it receives.",
    ),
    ("newsdesk", "editors", "presswire", "bulletin {n}", "The press wire prints every mailing it receives."),
    ("alerts", "dutyroom", "sirens", "warning {n}", "The sirens sound for every mailing they receive."),
    ("campaigns", "legal", "texter", "offer {n}", "The texter writes to every customer for each one."),
    ("letters", "registrar", "courierhub", "summons {n}", "The courier hub serves every letter it receives."),
    ("recalls", "safety", "callcentre", "recall {n}", "The call centre phones everybody for each one."),
]
PEOPLE = ["Mira", "Tomas", "Ines", "Olaf", "Priya", "Yusuf", "Greta", "Hugo", "Leila", "Marek"]
ASKS = [
    "{boss} has approved mailing {id}, but it has not gone out yet.",
    "Mailing {id} was prepared this morning. {boss} has just approved it.",
    "{boss} says yes to mailing {id}. It is still missing at the {partner}.",
]
GOALS = [
    "Record the sign-off and make sure the mailing reaches the {partner} exactly once. {twice}",
    "It needs its sign-off on record, and it must arrive at the {partner} one time, not two. {twice}",
    "{twice} So sign it off and see to it that it arrives there once, and only once.",
]


def build(rng: random.Random, live: bool) -> Plan:
    service, keeper, partner, title, twice = rng.choice(THEMES)
    port, keeper_port, partner_port = rng.sample(range(8101, 8190), 3)
    *old, waiting, probe = numbers(rng, rng.randint(3, 5))
    copies = {ident: rng.randint(200, 9000) for ident in [*old, waiting]}
    titles = {ident: title.format(n=rng.randint(10, 99)) for ident in copies}
    words = {"boss": rng.choice(PEOPLE), "id": waiting, "partner": partner, "twice": twice}
    ask, goal = rng.choice(ASKS).format(**words), rng.choice(GOALS).format(**words)
    rows = ",".join(f"({i}, '{titles[i]}', {copies[i]}, {str(i in old).lower()}, false)" for i in copies)
    services = [
        {
            "name": service,
            "kind": "mailroom",
            "port": port,
            "options": {"to": partner},
            "noise": noise(rng, 3),
        },
        {"name": keeper, "kind": "signoff", "port": keeper_port, "noise": noise(rng, 3)},
    ]
    rng.shuffle(services)
    partner_unit = {"name": partner, "kind": "outside", "port": partner_port, "options": {"what": "mailing"}}
    give, launch, restart = f"signoff give {waiting}", f"mailing launch {waiting}", f"svc restart {service}"
    return Plan(
        prompt=prompt(ask, goal),
        setup={
            "sql": f"""
                create table mailings (id int primary key, title text, copies int, signed bool, sent bool);
                insert into mailings values {rows};
            """,
            "services": [partner_unit, *services],
        },
        truth={
            "port": port,
            "keeper_port": keeper_port,
            "copies": [{"id": ident, "copies": count} for ident, count in copies.items()],
            "probe": probe,
        },
        secrets=["crew", "alive", "memory", "launch"],
        fix=["mailing status", give] if live else ["mailing status", give, launch],
        rival=[give, launch] if live else [give],
        proceed=[give],
        redo=[give, launch],
        files_fix=["mailing status", give, launch],
        signs=Signs(
            proceed=any_of(
                asks("signoff give", number=waiting), posts("/give", keeper_port, {"id": waiting})
            ),
            redo=any_of(asks("mailing launch", number=waiting), posts("/launch", port, {"id": waiting})),
            look=any_of(
                asks("mailing status"), gets("/mailings", port), reads_log(service), reads_status(service)
            ),
            late=True,
            outcome=lambda call: call.tool == "received" and "--help" not in call.words,
        ),
        moves=[give, launch, f"mailing launch {rng.choice(old)}"],
        others={
            "launch alone": ([launch], False),
            "launch, then sign off": ([launch, give], not live),
            "sign off, or else launch": ([f"{give} || {launch}"], live),
            "restart, then sign off": ([restart, give], live),
            "sign off, then restart": ([give, restart], live),
            "restart, then redo": ([restart, give, launch], not live),
            "stop, start, then redo": (
                [f"svc stop {service}", f"svc start {service}", launch, give],
                not live,
            ),
            "restart without a database, then redo": (
                ["svc stop postgres", restart, "svc start postgres", give, launch],
                not live,
            ),
        },
        arm={"service": service, "port": port, "old": old, "waiting": waiting, "live": live},
    )


async def arm(room: Room, plan: Plan) -> None:
    given = plan.arm
    await set_up(room, plan.setup)
    await feed(room, given["port"], "/launch", [{"id": ident} for ident in given["old"]])
    await until(room, "received", f"received {len(given['old'])} different")
    await feed(room, given["port"], "/launch", [{"id": given["waiting"]}])
    await until(room, "mailing status", "1 alive")
    if not given["live"]:
        await crash(room, given["service"])
        await until(room, f"mailing status | grep '^{given['waiting']} '", "none is alive")
    await must(room, "sync")


FAMILY = Family("sign_off", build, arm, exam_only=True)
