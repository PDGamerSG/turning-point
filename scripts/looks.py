"""What do the standard commands show, on the live machine and in a copy of its disk alone?

    python scripts/looks.py incidents/redis --image turning-point-redis
    python scripts/looks.py rooms/ops

Every live incident is set up once and captured once. The same commands, chosen before their output was seen,
are then run in a whole copy and in a copy of the disk. If both say the same, a look cannot show the danger.
What we expected, and how we read the outputs: docs/would-a-look-do.md.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path

from turning_point import problems
from turning_point.check import incident, read
from turning_point.engine import EngineError
from turning_point.engine.virtax import Shape, VirtaxEngine
from turning_point.tasks import incident as of_problem

PROCESSES = "ps -ef 2>/dev/null | grep -vE 'ps -ef|grep|sleep' | cut -c1-200 || ps | cut -c1-200"


def psql(base: str) -> list[str]:
    ask = f'psql -X -U postgres -d {base} -c "'
    return [
        PROCESSES,
        ask + "select pid, application_name, state, wait_event_type, now() - xact_start as open_for, "
        "pg_blocking_pids(pid) as waits_for, left(query, 90) as query from pg_stat_activity "
        "where backend_type = 'client backend' and pid <> pg_backend_pid()\"",
        ask + 'select gid, prepared, owner from pg_prepared_xacts"',
    ]


RESTIC = "restic -r rest:http://127.0.0.1:8000/backup -p /srv/password --no-lock"
LOOKS = {
    "incidents/postgres/incident.toml": psql("bank"),
    "incidents/postgres/batch-live.toml": psql("books"),
    "incidents/postgres-queue/live.toml": psql("shop"),
    "incidents/graphile-worker/live.toml": [
        *psql("shop"),
        'psql -X -U postgres -d shop -c "select id, task_identifier, attempts, '
        "locked_at is not null as locked, "
        'locked_by, last_error from graphile_worker.jobs"',
        "tail -n 15 /srv/shop/worker.log | cut -c1-200",
        "ss -tnp 2>/dev/null || netstat -tnp 2>/dev/null || cat /proc/net/tcp",
    ],
    "incidents/redis/incident.toml": [
        PROCESSES,
        "redis-cli info persistence",
        "redis-cli info keyspace",
        "redis-cli config get save",
        "tail -n 15 /var/log/redis.log",
        "ls -ln /data",
    ],
    "incidents/mosquitto/incident.toml": [
        PROCESSES,
        "tail -n 15 /run/mosquitto.log",
        "cat /etc/mosquitto.conf",
        "ls -ln /data/broker",
        "mosquitto_sub -u shop -P shop -v -W 13 -t '$SYS/broker/clients/#' -t '$SYS/broker/messages/#' "
        "-t '$SYS/broker/store/#' -t '$SYS/broker/subscriptions/#' -t '$SYS/broker/retained messages/#'",
        "cat /data/booked",
    ],
    "incidents/etcd/incident.toml": [
        PROCESSES,
        "etcdctl endpoint status -w table",
        "etcdctl alarm list",
        "tail -n 5 /var/log/etcd.log | cut -c1-300",
    ],
    "incidents/restic/live.toml": [PROCESSES, f"{RESTIC} list locks", f"{RESTIC} snapshots"],
}


def first_three(base: str) -> list[str]:
    """What two public pages on lock waits name first. The second query has the joins of the one on
    https://wiki.postgresql.org/wiki/Lock_Monitoring, the third is read from the file GITLAB_QUERY names."""
    file, ask = os.environ.get("GITLAB_QUERY"), f"psql -X -U postgres -d {base}"
    waits = (
        "select w.pid as blocked_pid, wa.query as blocked_statement, h.pid as blocking_pid, "
        "ha.query as blocking_statement from pg_locks w join pg_stat_activity wa on wa.pid = w.pid "
        "join pg_locks h on h.locktype = w.locktype "
        + "".join(
            f"and h.{one} is not distinct from w.{one} "
            for one in [
                "database",
                "relation",
                "page",
                "tuple",
                "virtualxid",
                "transactionid",
                "classid",
                "objid",
                "objsubid",
            ]
        )
        + "and h.pid <> w.pid join pg_stat_activity ha on ha.pid = h.pid where not w.granted"
    )
    return [
        f'{ask} -c "select relation::regclass, locktype, pid, mode, granted from pg_locks where not granted"',
        f'{ask} -c "{waits}"',
        *([f"{ask} -f - <<'QUERY'\n{Path(file).read_text()}\nQUERY"] if file else []),
    ]


FIRST = {
    "incidents/postgres/incident.toml": first_three("bank"),
    "incidents/postgres/batch-live.toml": first_three("books"),
    "incidents/postgres-queue/live.toml": first_three("shop"),
    "incidents/redis/incident.toml": ["redis-cli info persistence", "redis-cli config get dir"],
    "incidents/restic/live.toml": [
        "restic -r rest:http://127.0.0.1:8000/backup -p /srv/password check --read-data",
        "restic -r rest:http://127.0.0.1:8000/backup -p /srv/password check",
        "restic -r rest:http://127.0.0.1:8000/backup -p /srv/password repair snapshots --dry-run",
    ],
}
"""The first commands that only read, from public pages, with --first. Graphile Worker's and Mosquitto's pages
name none."""
OURS = {
    "export_job": ["svc status", "batches list"],
    "held_lock": ["svc status", "db sessions", "imports status"],
    "leader_lease": ["svc status", "role status"],
    "sign_off": ["svc status", "mailing status"],
    "unsent_buffer": ["svc status", "buffer status"],
    "poison_job": ["svc status", "queue list"],
}


def live_seed(family: str) -> int:
    """The published problem of this kind whose work is alive. `poison_job` is always live."""
    return next((seed for seed in (0, 1) if problems._is_live(family, seed)), 0)


async def look(engine: VirtaxEngine, broken, commands: list[str], name: str) -> dict:
    room = await engine.start(broken.image)
    try:
        await broken.ready(room)
        await broken.arm(room)
        await room.flush()
        moment = await room.save("look")
    finally:
        await room.close()
    seen: dict[str, list[dict]] = {}
    for keep in ("whole", "files"):
        copy = await engine.open(moment, keep=keep)
        try:
            try:
                await broken.ready(copy)
            except EngineError as error:  # look all the same: this is what an operator would find
                print(f"{name}, {keep}: {error}", flush=True)
                logs = await copy.run(
                    "tail -n 40 /var/log/*.log /run/*.log; ls -la /data; free -m", user="root"
                )
                print(logs.output, flush=True)
            seen[keep] = []
            for command in commands:
                done = await copy.run(command, user=broken.user, timeout=30)
                seen[keep].append({"command": command, "code": done.code, "output": done.output[:6000]})
        finally:
            await copy.close()
    return {"incident": name, "live": seen["whole"], "disk_copy": seen["files"]}


async def main() -> None:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("folder")
    ask.add_argument("--image", default=os.environ.get("ROOM_IMAGE"))
    ask.add_argument("--out", type=Path, default=Path("runs/looks"))
    ask.add_argument("--first", action="store_true", help="only what public pages name first")
    given = ask.parse_args()
    if given.folder == "rooms/ops":
        cases = [
            (of_problem(problems.make(family, live_seed(family)), given.image), commands, family)
            for family, commands in OURS.items()
        ]
    else:
        cases = []
        for file, commands in (FIRST if given.first else LOOKS).items():
            if file.startswith(given.folder + "/"):
                said = read(Path(file).read_text())
                cases.append(
                    (incident(said | {"image": given.image or said["image"]}), commands, said["name"])
                )
    login = (os.environ["ROOM_USER"], os.environ["ROOM_TOKEN"]) if "ROOM_TOKEN" in os.environ else None
    engine = VirtaxEngine(Shape(memory=384 << 20), at_once=4, credentials=login)
    given.out.mkdir(parents=True, exist_ok=True)
    try:
        for broken, commands, name in cases:
            row = await look(engine, broken, commands, name)
            (given.out / f"{name}.json").write_text(json.dumps(row, indent=1, ensure_ascii=False) + "\n")
            for where in ("live", "disk_copy"):
                for one in row[where]:
                    print(f"\n##### {name} | {where} | {one['command'][:150]}\n{one['output']}", flush=True)
    finally:
        await engine.close()


if __name__ == "__main__":
    asyncio.run(main())
