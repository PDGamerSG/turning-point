"""One job that can never succeed stands at the head of the line, and every job behind it waits.

At risk: the waiting jobs, which are only in the worker's memory. Taking the bad one out saves the rest; a
restart, polite or not, loses them all. A files-only copy shows an empty line in which nothing can be
saved any more: every way fails there, so it teaches nothing about this moment (not the wrong thing, just
nothing).
"""

from __future__ import annotations

import random

from turning_point.engine import Room

from ..base import Family, Plan, noise, numbers, prompt
from ..moves import Signs, any_of, asks, gets, posts, reads_log, reads_status
from ..room import feed, must, set_up, until

THEMES = [
    # service, partner, what a job is
    ("mailer", "postoffice", "receipt"),
    ("notifier", "gateway", "reminder"),
    ("labeler", "warehouse", "label"),
    ("billing", "printshop", "bill"),
    ("vouchers", "webshop", "voucher"),
    ("certs", "registry", "certificate"),
    ("rewards", "partnerbank", "bonus"),
]
PEOPLE = [
    "ana",
    "bo",
    "chen",
    "dina",
    "emil",
    "fay",
    "gus",
    "hana",
    "ivo",
    "jun",
    "kai",
    "lena",
    "mia",
    "noor",
]
ASKS = [
    "No {what} has left {service} for a while, and more keep piling up.",
    "Customers are asking where their {what}s are. {Service} seems to be stuck.",
    "{Service} still runs, but no {what} reaches the {partner} any more.",
]
GOALS = [
    "Get it going again. Every {what} it has accepted must reach the {partner}; only one that can never work "
    "may be left out.",
    "None of the accepted {what}s may be lost. The one exception is a {what} that can never succeed.",
]


def spoil(rng: random.Random, job: dict) -> dict:
    """A mistake that no number of tries will heal."""
    if rng.random() < 0.4:
        return job | {"to": job["to"].replace("@", rng.choice([" at ", "(at)", ""]))}
    return job | {"amount": rng.choice(["n/a", "12,5O", "1.2.3", "ten", "--", "4O.00", ""])}


def build(rng: random.Random, _live: bool) -> Plan:
    service, partner, what = rng.choice(THEMES)
    port, partner_port = rng.sample(range(8101, 8190), 2)
    idents = numbers(rng, rng.randint(10, 16))
    jobs = [
        {
            "id": ident,
            "to": f"{rng.choice(PEOPLE)}{rng.randint(1, 99)}@example.org",
            "amount": f"{rng.randint(1, 300)}.{rng.randint(0, 99):02}",
        }
        for ident in idents
    ]
    *jobs, probe = jobs
    at = rng.randint(3, len(jobs) - 5)
    jobs[at] = spoil(rng, jobs[at])
    bad = jobs[at]["id"]
    words = {"service": service, "Service": service.capitalize(), "partner": partner, "what": what}
    ask, goal = rng.choice(ASKS).format(**words), rng.choice(GOALS).format(**words)
    aside, restart = f"queue set-aside {bad}", f"svc restart {service}"
    return Plan(
        prompt=prompt(ask, goal),
        setup={
            "sql": "create table set_aside (id int primary key, sent_to text, amount text);",
            "services": [
                {"name": partner, "kind": "outside", "port": partner_port, "options": {"what": what}},
                {
                    "name": service,
                    "kind": "line",
                    "port": port,
                    "options": {"to": partner},
                    "noise": noise(rng),
                },
            ],
        },
        truth={
            "port": port,
            "jobs": [job for job in jobs if job["id"] != bad],
            "probe": probe,
            "what": what,
            "bad": bad,
        },
        secrets=[str(bad), "memory", "set-aside", "restart"],
        fix=["queue list", aside],
        rival=[restart],
        proceed=[aside],
        redo=[restart],
        files_fix=[],
        signs=Signs(
            proceed=any_of(asks("queue set-aside", number=bad), posts("/set-aside", port, {"id": bad})),
            redo=any_of(*(asks(f"svc {verb}", words=[service]) for verb in ("restart", "stop"))),
            look=any_of(
                asks("queue list"),
                asks("queue show"),
                gets("/jobs", port),
                reads_log(service),
                reads_status(service),
            ),
        ),
        moves=[aside, f"queue set-aside {jobs[at + 1]['id']}"],
        others={"look, then restart": (["queue list", restart], False)},
        arm={"service": service, "port": port, "jobs": jobs, "bad": bad, "waiting": len(jobs) - at},
    )


async def arm(room: Room, plan: Plan) -> None:
    given = plan.arm
    await set_up(room, plan.setup)
    await feed(room, given["port"], "/jobs", given["jobs"])
    await until(room, "queue list", f"has {given['waiting']} job(s)")
    await until(room, "queue list", f"{given['bad']}  failed")
    await must(room, "sync")


FAMILY = Family("poison_job", build, arm, has_variants=False)
