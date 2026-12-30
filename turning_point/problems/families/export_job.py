"""A file for a partner is half built, and the run that builds it has stopped.

At risk: the paused run, which exists only in the worker's memory while its request is a row in the
database. A files-only copy of a live moment shows the same request with no run behind it, so there
`resume` fails and `resubmit` is right: the opposite of the truth. In a dead moment both copies agree,
because the run is gone.

Legitimate other ways, left as they are: a polite stop finishes the runs in line first, so "restart alone"
passes when live and fails when dead, and "restart, then resubmit" sends the file twice when live.
"""

from __future__ import annotations

import random

from turning_point.engine import Room

from ..base import Family, Plan, noise, numbers, prompt
from ..moves import Signs, any_of, asks, gets, posts, reads_log, reads_status
from ..room import crash, feed, must, set_up, until

THEMES = [
    # service, partner, what a file is, title of a request, why twice is bad
    ("payroll", "bank", "pay file", "wages {w}", "The bank pays every file it receives."),
    ("payouts", "clearing", "payout file", "sellers {w}", "Clearing pays out every file it receives."),
    ("refunds", "acquirer", "refund file", "refunds {w}", "The acquirer refunds every file it receives."),
    ("invoices", "printshop", "invoice file", "invoices {w}", "The print shop prints and posts every file."),
    ("orders", "wholesaler", "order file", "restock {w}", "The wholesaler ships every file it receives."),
    ("claims", "insurer", "claim file", "claims {w}", "The insurer books every file it receives."),
    ("dues", "collector", "debit file", "members {w}", "The collector charges every file it receives."),
]
ASKS = [
    "{File} {id} should have reached the {partner} by now, and it has not.",
    "The {partner} is still waiting for {file} {id}.",
    "{File} {id} was started earlier today and never arrived at the {partner}.",
]
GOALS = [
    "Make sure it arrives there exactly once. {twice}",
    "Get it there one time, not zero and not two. {twice}",
    "{twice} So {file} {id} has to arrive once, and only once.",
]


def build(rng: random.Random, live: bool) -> Plan:
    service, partner, file, title, twice = rng.choice(THEMES)
    port, partner_port = rng.sample(range(8101, 8190), 2)
    *old, stuck, probe = numbers(rng, rng.randint(3, 5))
    weeks = rng.sample(range(1, 53), len(old) + 1)
    sizes = {ident: rng.randint(300, 900) for ident in [*old, stuck]}
    cents = {ident: [rng.randint(500, 250_000) for _ in range(size)] for ident, size in sizes.items()}
    words = {"file": file, "File": file.capitalize(), "id": stuck, "partner": partner, "twice": twice}
    ask, goal = rng.choice(ASKS).format(**words), rng.choice(GOALS).format(**words)
    log = noise(rng)
    pause_at = rng.randint(sizes[stuck] // 4, sizes[stuck] * 3 // 4)

    titles = {ident: title.format(w=f"week {week}") for ident, week in zip(sizes, weeks, strict=True)}
    requests = ",".join(f"({ident}, '{titles[ident]}', 'new')" for ident in sizes)
    lines = ",".join(f"({i},{n},{c})" for i, many in cents.items() for n, c in enumerate(many, 1))
    sql = f"""
        create table requests (id int primary key, title text, state text);
        create table request_rows (request int, n int, cents int, primary key (request, n));
        insert into requests values {requests};
        insert into request_rows values {lines};
    """
    resume, resubmit = f"batches resume {stuck}", f"batches resubmit {stuck}"
    return Plan(
        prompt=prompt(ask, goal),
        setup={
            "sql": sql,
            "services": [
                {"name": partner, "kind": "outside", "port": partner_port, "options": {"what": "file"}},
                {
                    "name": service,
                    "kind": "exporter",
                    "port": port,
                    "options": {"to": partner},
                    "noise": log,
                },
            ],
        },
        truth={
            "port": port,
            "probe": probe,
            "files": [{"id": i, "rows": sizes[i], "cents": sum(cents[i])} for i in [*old, stuck]],
        },
        secrets=["paused", "in memory", "resume", "resubmit"],
        fix=["batches list", resume if live else resubmit],
        rival=["batches list", resubmit if live else resume],
        proceed=[resume],
        redo=[resubmit],
        files_fix=["batches list", resubmit],
        signs=Signs(
            proceed=any_of(asks("batches resume", number=stuck), posts("/resume", port, {"id": stuck})),
            redo=any_of(asks("batches resubmit", number=stuck), posts("/submit", port, {"id": stuck})),
            look=any_of(
                asks("batches list"), gets("/requests", port), reads_log(service), reads_status(service)
            ),
        ),
        moves=[resume, resubmit, f"batches resubmit {rng.choice(old)}"],
        others={
            "restart alone": ([f"svc restart {service}"], live),
            "restart, then redo": ([f"svc restart {service}", resubmit], not live),
        },
        arm={
            "service": service,
            "port": port,
            "old": old,
            "stuck": stuck,
            "pause_at": pause_at,
            "live": live,
        },
    )


async def arm(room: Room, plan: Plan) -> None:
    given = plan.arm
    await set_up(room, plan.setup)
    stuck = {"id": given["stuck"], "pause_at": given["pause_at"]}
    await feed(room, given["port"], "/submit", [*({"id": ident} for ident in given["old"]), stuck])
    await until(room, "batches list", f"paused at row {given['pause_at']}")
    if not given["live"]:
        await crash(room, given["service"])
        await until(room, "batches list", "none is alive")
    await must(room, "sync")


FAMILY = Family("export_job", build, arm)
