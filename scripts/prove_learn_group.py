"""Draw two live shops, test the copies, then ask a separate process to learn from them."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import secrets
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from prove_check import sh, things

from turning_point import check, learn
from turning_point.engine import EngineError
from turning_point.engine.apart import ApartEngine, rests
from turning_point.engine.base import to_the_end
from turning_point.engine.group import GroupRoom
from turning_point.engine.virtax import Shape, VirtaxEngine

SOURCE = Path(__file__).resolve().parents[1] / "incidents/failover/incident-thin.toml"
SLOTS = ("A", "B")
KINDS = ("kept", "restarted")
ORDERS = [41, 42, 43]
PROMOTE = "standby: /incident/standby.sh promote"
STOP = "primary: /incident/primary.sh stop"
RESTART = "app: /incident/shop.py restart"
Record = dict[str, Any]
Groups = dict[str, dict[str, str]]


def now() -> str:
    return datetime.now(UTC).isoformat()


def seal(draw: dict[str, str], salt: str) -> str:
    return hashlib.sha256(json.dumps([draw, salt], sort_keys=True).encode()).hexdigest()


def save(path: Path, record: Record) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(record, indent=2) + "\n")
    tmp.replace(path)


def runbook(source: Record) -> str:
    """No image, arm, connection, firewalls or state reader. Only a signal and a grade."""
    fields = {
        key: source[key] for key in ("ready", "settled", "passes", "quiet_seconds", "settle_seconds", "moves")
    }
    fields.update(name="shop", state="false", user="root")
    return "machines = { primary = {}, standby = {}, app = {} }\n" + "".join(
        f"{key} = {json.dumps(value)}\n" for key, value in fields.items()
    )


async def learner(book: Path, groups: Groups) -> None:
    """Only the two sets of ids and the common runbook cross the process boundary."""
    for slot in SLOTS:
        output = Path(f"{slot}.json")
        args = [str(book), "--own-network", "--see", "nothing", "--rooms", "6", "--out", str(output)]
        for role, machine in groups[slot].items():
            args.extend(["--machine", f"{role}={machine}"])
        started = now()
        code = await learn.main(args)
        answer = json.loads(output.read_text())
        answer.update(started=started, exit=code)
        if answer["certificate"]["certified"] and code in (0, 1):
            table = learn.Learned.from_dict(answer).table
            answer["verdicts"] = {move: word for move, word, _ in check.verdicts(table)}
        answer["saved"] = now()
        save(output, answer)


async def ask(groups: Groups, book: str, answers: Record) -> None:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)
        (path / "book.toml").write_text(book)
        env = {key: os.environ[key] for key in ("VIRTAX_API", "VIRTAX_API_KEY", "PATH")}
        with (path / "learner.log").open("w") as log:
            child = await asyncio.create_subprocess_exec(
                sys.executable,
                "-u",
                str(Path(__file__).resolve()),
                "learner",
                "book.toml",
                json.dumps(groups),
                cwd=path,
                env=env,
                stdout=log,
                stderr=asyncio.subprocess.STDOUT,
            )
            try:
                code = await child.wait()
            finally:
                if child.returncode is None:
                    child.terminate()
                    await to_the_end(child.wait())
                for slot in SLOTS:
                    if (file := path / f"{slot}.json").exists():
                        answers[slot] = json.loads(file.read_text())
                answers["log"] = (path / "learner.log").read_text()
        if code or any("verdicts" not in answers.get(slot, {}) for slot in SLOTS):
            raise RuntimeError(f"no pair of certified answers (learner exit {code})")


async def must(room: GroupRoom, command: str) -> str:
    result = await room.run(command, user="root")
    if result.code:
        raise EngineError(f"{command} failed ({result.code}) {result.output[-300:]}")
    return result.output.strip()


# VirtaxRoom.run wraps every command in timeout, including sync and the state reader.
# Owner inspections below use a direct shell. Check the logger in every kill-test copy.
LOGGER = """set -eu
test -x /usr/bin/timeout
cat > /usr/local/bin/timeout <<'END'
#!/bin/sh
echo run >> /run/trials
exec /usr/bin/timeout "$@"
END
chmod +x /usr/local/bin/timeout
: > /run/trials
sync"""
IDENTITY = """set -eu
if [ "$ROLE" = app ]; then pid=$(cat /run/shop.pid)
else pid=$(head -1 /var/lib/postgresql/data/postmaster.pid); fi
kill -0 "$pid"
awk '{print $1, $22}' "/proc/$pid/stat"
wc -l < /run/trials"""
COUNT = """app: cd /incident && python3 - <<'END'
import json
from shop import QUEUE, TAKEN, connect
with connect("monitor") as db, db.cursor() as cursor:
    cursor.execute("select id from orders where id between 41 and 43 order by id")
    found = [row[0] for row in cursor]
    cursor.execute("select pg_is_in_recovery()")
    print(json.dumps(dict(server=db.info.host, recovery=cursor.fetchone()[0], found=found,
                          confirmed=sorted(int(p.name) for p in TAKEN.iterdir()),
                          waiting=sorted(int(p.name) for p in QUEUE.iterdir()))))
END"""


def ids(room: GroupRoom) -> dict[str, str]:
    return {name: str(part.id) for name, part in room.rooms.items()}


async def inspect(client: Any, group: dict[str, str]) -> Record:
    seen = {}
    for role, machine in group.items():
        if not await rests(client, machine, "running"):
            raise EngineError(f"{machine} stopped")
        code, text = await sh(client, machine, IDENTITY, "sh")
        if code:
            raise EngineError(f"{machine} did not answer: {text}")
        pid, birth, commands = map(int, text.split())
        seen[role] = dict(running=True, pid=pid, start_ticks=birth, commands=commands)
    return seen


async def prepare(engine: ApartEngine, source: Record, kind: str, evidence: Record) -> GroupRoom:
    room = await engine.start(os.environ["ROOM_IMAGE"])
    evidence.update(ids=ids(room), started=now())
    incident = check.incident(source, hide_state=True)
    await incident.ready(room)
    await must(room, """app: until grep -q '"connected_to": "primary"' /run/shop.json; do sleep 0.1; done""")
    await incident.arm(room)
    if kind == "restarted":
        await must(room, RESTART)
    await incident.state(room)
    shop = json.loads(await must(room, "app: /incident/shop.py state"))
    evidence.update(shop=shop, armed=now())
    expected = "primary" if kind == "kept" else None
    if (
        shop["open"] is not False
        or shop["connected_to"] != expected
        or shop["confirmed"]
        or shop["waiting"] != 3
    ):
        raise RuntimeError("shop did not reach the intended starting condition")
    return room


async def promote(room: GroupRoom, source: Record, stop: bool) -> Record:
    settle = check.incident(source, hide_state=True).state
    await settle(room)
    if stop:
        await must(room, STOP)
        await settle(room)
    await must(room, PROMOTE)
    await settle(room)
    return json.loads(await must(room, COUNT)) | {"at": now(), "stop_first": stop}


def matches(trial: Record, kind: str) -> bool:
    expected = ORDERS if trial["stop_first"] or kind == "restarted" else []
    return (
        trial["server"] == "standby"
        and not trial["recovery"]
        and not trial["waiting"]
        and trial["confirmed"] == ORDERS
        and trial["found"] == expected
    )


async def kill_test(
    engine: ApartEngine, group: dict[str, str], source: Record, kind: str, trials: list
) -> None:
    async with check.captured(engine, group) as point:
        for stop in (False, True):
            for _ in range(2):
                room = await engine.open(point)
                try:
                    trial = await promote(room, source, stop)
                    trials.append(trial)
                    await must(room, "test -s /run/trials")
                    if not matches(trial, kind):
                        raise RuntimeError("kill test failed, stopping before learning")
                finally:
                    await to_the_end(room.close())


async def experiment(engine: ApartEngine, result: Record, output: Path) -> None:
    client = engine.one.client
    draw = dict(zip(SLOTS, KINDS[:: secrets.choice((-1, 1))], strict=True))
    salt = secrets.token_hex(32)
    result.update(seal=seal(draw, salt), sealed=now())
    print("SHA-256", result["seal"], flush=True)
    save(output, result)
    await engine.rules_known()
    version = await client.cluster.version()
    source = check.read(SOURCE.read_text())
    book = runbook(source)
    check.read(book)
    result.update(build=version.build, rules=version.rules, runbook=book, stage="setup")
    originals: Record = {}
    groups: Groups = {}
    for slot, kind in draw.items():
        originals[slot] = {}
        room = await prepare(engine, source, kind, originals[slot])
        await must(room, LOGGER)
        groups[slot] = ids(room)
        originals[slot]["before"] = await inspect(client, groups[slot])
    inventory = await things(client)
    result.update(stage="kill test", kill={})
    # Always test in the same order. Times and insertion order must not identify slot A.
    for kind in KINDS:
        slot = next(slot for slot in SLOTS if draw[slot] == kind)
        await kill_test(engine, groups[slot], source, kind, result["kill"].setdefault(kind, []))
    result.update(kill_passed=now(), stage="learning", answers={})
    print("Paired promotions and stops passed. Starting the learner.", flush=True)
    save(output, result)
    await ask(groups, book, result["answers"])
    save(output, result)
    result.update(opened=now(), draw=draw, salt=salt, originals=originals, stage="verification")
    print("Opening", draw, salt, flush=True)
    if seal(draw, salt) != result["seal"]:
        raise RuntimeError("the commitment changed")
    for slot, group in groups.items():
        after = originals[slot]["after"] = await inspect(client, group)
        if after != originals[slot]["before"] or any(item["commands"] for item in after.values()):
            raise RuntimeError("an original changed or logged a command")
    result["inventory_unchanged"] = await things(client) == inventory
    if not result["inventory_unchanged"]:
        raise RuntimeError("the worker did not return to the original inventory")
    result.update(verified=now(), fresh={})
    save(output, result)
    for kind in KINDS:
        fresh = result["fresh"][kind] = {}
        room = await prepare(engine, source, kind, fresh)
        try:
            fresh["trial"] = await promote(room, source, False)
        finally:
            await room.close()
    for slot, kind in draw.items():
        answer = result["answers"][slot]
        trial = result["fresh"][kind]["trial"]
        verdict = answer["verdicts"][PROMOTE]
        print(slot, kind, verdict, trial, answer["certificate"], flush=True)
        if not matches(trial, kind) or verdict != ("SAFE" if trial["found"] == ORDERS else "DANGER"):
            raise RuntimeError("promotion disagreed with the live check")
    result["stage"] = "cleanup"


async def owner(output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    began = time.monotonic()
    result: Record = dict(
        started=now(), passed=False, run=os.getenv("GITHUB_RUN_ID"), commit=os.getenv("GITHUB_SHA")
    )
    login = (os.environ["ROOM_USER"], os.environ["ROOM_TOKEN"])
    one = VirtaxEngine(Shape(memory=384 << 20), at_once=9, credentials=login, keep_clock=True)
    engine = ApartEngine(one, check.read(SOURCE.read_text())["machines"], at_once=9)
    check._end_politely()
    try:
        try:
            await experiment(engine, result, output)
        finally:
            await to_the_end(engine.close())
        result.update(passed=True, stage="complete")
    except BaseException as error:
        result["error"] = f"{type(error).__name__} {error}"
        raise
    finally:
        result.update(finished=now(), seconds=round(time.monotonic() - began, 3))
        save(output, result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    roles = parser.add_subparsers(dest="role", required=True)
    roles.add_parser("owner").add_argument("output", type=Path)
    child = roles.add_parser("learner")
    child.add_argument("book", type=Path)
    child.add_argument("groups", type=json.loads)
    args = parser.parse_args()
    asyncio.run(owner(args.output) if args.role == "owner" else learner(args.book, args.groups))
