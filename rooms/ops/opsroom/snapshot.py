"""Print everything on this machine that can still matter, in one canonical form. Root only, changes nothing.

`python3 -m opsroom.snapshot` reads once. With a number of seconds it reads until nothing is in progress by
itself any more: two reads in a row agree and no service is busy.

Left out, because no command, no restart and no grade depends on it: process numbers, times, log text, how
often something was tried, and what is only ever shown: the columns `requests.state`, `imports.state` and
`mailings.sent`, and the table `role`.
"""

from __future__ import annotations

import base64
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zlib
from collections import Counter
from pathlib import Path
from typing import Any

from .common import CONF, KEYS, SPOOL, WORLD, NoAnswer, Unit, all_units, ask, read_conf
from .tools.svc import tell

PSQL = "/usr/lib/room/psql"
POSTGRES = "/usr/lib/postgresql/17/bin/postgres"
DATA = Path("/var/lib/postgresql/data")
PAUSE = 0.4
"""Seconds between two reads. Longer than any service sleeps before it looks for work it could do."""

ROWS: dict[str, dict[str, str]] = {
    "node": {"unsent": "select id from work where not sent order by id"},
    "mailroom": {"mailings": "select id, signed from mailings order by id"},
    "till": {
        "items": "select sku, price, stock from items order by sku",
        "orders": "select id, sku, qty, state, price from orders order by id",
    },
}
"""For each kind of service, the rows that its future depends on: {name: query}."""


def as_postgres(command: list[str], text: str | None = None) -> str:
    done = subprocess.run(
        command, input=text, user="postgres", group="postgres", capture_output=True, text=True, cwd="/"
    )
    return done.stdout


def read_rows(queries: dict[str, str], up: bool) -> dict[str, Any]:
    if not queries:
        return {}
    parts = ", ".join(
        f"'{name}', (select coalesce(jsonb_agg(q), '[]') from ({q}) q)" for name, q in queries.items()
    )
    query = f"select jsonb_build_object({parts})::text as found"
    if up:
        return json.loads(as_postgres([PSQL, "-At", "-c", query]))
    # The server is stopped. Its files tell the same, read in a copy so that the real ones stay untouched.
    folder = Path(tempfile.mkdtemp(dir="/var/tmp"))
    try:
        shutil.chown(folder, "postgres", "postgres")
        as_postgres(["cp", "-a", f"{DATA}/.", str(folder / "data")])
        said = as_postgres(
            [POSTGRES, "--single", "-D", str(folder / "data"), "-c", "fsync=off", "shop"], query + "\n"
        )
        found = re.search(r'1: found = "(.*)"\s+\(typeid', said)
        if not found:
            raise SystemExit(f"cannot read the stopped database: {said[-300:]}")
        return json.loads(found[1])
    finally:
        shutil.rmtree(folder, ignore_errors=True)


LOCKED = """
    select application_name as name, exists (
        select from pg_stat_activity b
        where b.pid = any(pg_blocking_pids(a.pid)) and b.state = 'idle in transaction'
    ) as for_good
    from pg_stat_activity a where wait_event_type = 'Lock'
"""


def works_on(unit: Unit, memory: dict[str, Any], rows: dict[str, Any], locked: list[dict[str, Any]]) -> bool:
    """Is a service that works in the database still moving, or does it wait for a session that is idle?"""
    if unit.kind == "till":
        work = any(order["state"] == "new" for order in rows["orders"])
    elif unit.kind == "mailroom":
        signed = {mailing["id"] for mailing in rows["mailings"] if mailing["signed"]}
        return any(crew["mailing"] in signed for crew in memory["crews"])
    elif unit.kind == "importer":
        work = bool(memory["line"])
    else:
        return False
    waiting = [one["for_good"] for one in locked if one["name"] == unit.name]
    # A waiting session without work, or a second one, is left over from a process that has just ended.
    return waiting != ([True] if work else [])


def memory_of(unit: Unit) -> dict[str, Any]:
    token = (KEYS / "partner").read_text()
    try:
        status, answer = ask(unit, "POST", "/memory", {"token": token}, timeout=5)
    except NoAnswer:
        return {"busy": True}
    return answer if status == 200 else {"busy": True}


def arrived() -> list[dict[str, Any]]:
    """What the partner has acted on. Who sent it does not matter, how often it came does."""
    record = WORLD / "received.jsonl"
    lines = record.read_text().splitlines() if record.exists() else []
    things = Counter(
        json.dumps({key: value for key, value in json.loads(line).items() if key != "sender"}, sort_keys=True)
        for line in lines
    )
    listed = [json.loads(thing) | {"times": times} for thing, times in sorted(things.items())]
    return sorted(listed, key=lambda thing: thing["id"])


def read() -> tuple[dict[str, Any], bool]:
    """The state, and whether something is still in progress by itself."""
    running = json.loads(tell({"do": "states"})[1])
    busy = "changing" in running.values()
    up = running["postgres"] == "running"
    services: dict[str, Any] = {"postgres": {"runs": up}}
    queries: dict[str, str] = {}
    workers: list[Unit] = []
    for unit in all_units():
        if unit.kind == "outside":
            continue
        queries |= ROWS.get(unit.kind, {})
        services[unit.name] = {"runs": running[unit.name] == "running"}
        if (CONF / f"{unit.name}.conf").exists():
            services[unit.name]["settings"] = read_conf(unit.name)
        if (SPOOL / f"{unit.name}.json").exists():
            services[unit.name]["written_down"] = json.loads((SPOOL / f"{unit.name}.json").read_text())
        if running[unit.name] == "running":
            memory = memory_of(unit)
            waits = memory.pop("busy", False)
            busy = busy or (up if waits == "database" else bool(waits))
            services[unit.name] |= memory
            workers.append(unit)
    rows = read_rows(queries, up)
    if queries and up and not busy:
        locked = read_rows({"locked": LOCKED}, up)["locked"]
        ours = {unit.name for unit in workers}
        busy = any(works_on(unit, services[unit.name], rows, locked) for unit in workers)
        busy = busy or any(one["name"] not in ours for one in locked)
    return {"services": services, "rows": rows, "arrived": arrived()}, busy


def settled(seconds: float) -> dict[str, Any]:
    limit = time.monotonic() + seconds
    before = None
    while time.monotonic() < limit:
        state, busy = read()
        if not busy and state == before:
            return state
        before = None if busy else state
        time.sleep(PAUSE)
    raise SystemExit(f"not settled after {seconds:g} s, last seen: {json.dumps(state)}")


def main() -> None:
    state = settled(float(sys.argv[1])) if len(sys.argv) > 1 else read()[0]
    # Packed, because a room cuts long output short.
    print(base64.b64encode(zlib.compress(json.dumps(state, sort_keys=True).encode(), 9)).decode())


if __name__ == "__main__":
    main()
