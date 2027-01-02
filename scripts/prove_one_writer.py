"""Learn each live shop in isolation. Check both command orders on four fresh groups."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import secrets
import signal
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import IO, Any

from prove_check import things
from prove_learn_group import (
    COUNT,
    KINDS,
    LOGGER,
    PROMOTE,
    RESTART,
    SLOTS,
    SOURCE,
    STOP,
    Groups,
    Record,
    ids,
    inspect,
    matches,
    must,
    now,
    runbook,
    save,
    seal,
)

from turning_point import check, learn
from turning_point.engine import EngineError
from turning_point.engine.apart import ApartEngine
from turning_point.engine.base import NO_ANSWER, to_the_end
from turning_point.engine.group import GroupRoom
from turning_point.engine.virtax import Shape, VirtaxEngine

LEARN_SECONDS = 140 * 60
GRADE = SOURCE.parents[1] / "one-writer/passes.sh"
ORDERS = {"promote_then_stop": (PROMOTE, STOP), "stop_then_promote": (STOP, PROMOTE)}


def source_book() -> Record:
    return check.read(SOURCE.read_text()) | {"passes": GRADE.read_text()}


def draw_plan(source: Record) -> Record:
    rng = secrets.SystemRandom()
    tests = [*source["names"].values(), "power cut", *ORDERS] * 2
    return {
        "draw": dict(zip(SLOTS, rng.sample(KINDS, 2), strict=True)),
        "slots": rng.sample(SLOTS, 2),
        "tests": {slot: rng.sample(tests, len(tests)) for slot in SLOTS},
    }


async def watch(child: asyncio.subprocess.Process, client: Any, interval: float = 60) -> int:
    """A live trial normally makes new groups every few seconds. Never infer a grade from a stall."""
    last = None
    unchanged = 0
    while True:
        try:
            return await asyncio.wait_for(child.wait(), interval)
        except TimeoutError:
            pass
        async with asyncio.timeout(30):
            machines = {str(item.id) for item in await client.machine.list()}
        if child.returncode is not None:
            return child.returncode
        unchanged = unchanged + 1 if machines == last else 0
        last = machines
        if unchanged >= 6:
            child.send_signal(signal.SIGUSR2)
            child.send_signal(signal.SIGUSR1)
            await asyncio.sleep(1)
            raise RuntimeError("the same machine IDs for six minutes during learning")


@contextmanager
def recovery(output: Path, plan: Record, salt: str) -> Iterator[dict[str, IO[str]]]:
    """Write the opening before setup. Keep log descriptors open across the ownership change."""
    private = output.parent / "private"
    private.mkdir(mode=0o700)
    save(private / "opening.json", {"plan": plan, "salt": salt, "seal": seal(plan, salt)})
    with ExitStack() as stack:
        logs = {slot: stack.enter_context((private / f"{slot}.log").open("w+")) for slot in SLOTS}
        if os.getenv("PRIVATE_DRAW"):
            # Only the upload step restores access. Children cannot use sudo to read the files.
            subprocess.run(["sudo", "-n", "chown", "root:root", str(private)], check=True)
            if os.access(private, os.X_OK):
                raise RuntimeError("the recovery directory is still accessible")
        else:
            # Local runs use a directory with no access during the experiment.
            private.chmod(0)
            stack.callback(private.chmod, 0o700)
        yield logs


async def ask(group: dict[str, str], book: str, answer: Record, client: Any, log: IO[str]) -> None:
    """Keep each answer in owner memory until both children have exited."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder)
        (path / "book.toml").write_text(book)
        args = ["book.toml", "--own-network", "--see", "nothing", "--rooms", "6", "--out", "answer.json"]
        for role, machine in group.items():
            args.extend(["--machine", f"{role}={machine}"])
        env = {key: os.environ[key] for key in ("VIRTAX_API", "VIRTAX_API_KEY", "PATH")}
        prefix = ["setpriv", "--no-new-privs"] if os.getenv("PRIVATE_DRAW") else []
        answer.update(started=now(), limit_seconds=LEARN_SECONDS)
        print("Started", answer["started"], file=log, flush=True)
        child = await asyncio.create_subprocess_exec(
            *prefix,
            sys.executable,
            "-I",
            "-u",
            str(Path(__file__).resolve().with_name("one_writer_child.py")),
            *args,
            cwd=path,
            env=env,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=log,
            stderr=asyncio.subprocess.STDOUT,
        )
        answer["pid"] = child.pid
        try:
            async with asyncio.timeout(LEARN_SECONDS):
                code = await watch(child, client)
        except TimeoutError:
            print("Timed out", now(), file=log, flush=True)
            raise
        finally:
            if child.returncode is None:
                child.terminate()
                try:
                    await asyncio.wait_for(child.wait(), timeout=60)
                except TimeoutError:
                    child.kill()
                    await to_the_end(child.wait())
            print("Exit", child.returncode, now(), file=log, flush=True)
            log.seek(0)
            answer.update(exit=child.returncode, log=log.read())
            if (path / "answer.json").exists():
                answer.update(json.loads((path / "answer.json").read_text()))
        if code not in (0, 1) or not answer.get("certificate", {}).get("certified"):
            raise RuntimeError(f"no certified answer (exit {code})")
        table = learn.Learned.from_dict(answer).table
        answer["verdicts"] = {move: word for move, word, _ in check.verdicts(table)}
        answer["saved"] = now()


async def prepare(engine: ApartEngine, source: Record, kind: str, evidence: Record) -> GroupRoom:
    room = await engine.start(os.environ["ROOM_IMAGE"])
    evidence.update(ids=ids(room), started=now())
    await must(room, LOGGER)
    evidence["logging"] = now()
    incident = check.incident(source, hide_state=True)
    await incident.ready(room)
    await must(room, """app: until grep -q '"connected_to": "primary"' /run/shop.json; do sleep 0.1; done""")
    await incident.arm(room)
    if kind == "restarted":
        await must(room, RESTART)
        evidence["restarted"] = now()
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
        raise RuntimeError("unexpected shop at setup")
    return room


async def trial(room: GroupRoom, source: Record, steps: learn.Word, record: Record) -> None:
    """The last action in this group is the entire grade, which can place another order."""
    incident = check.incident(source, hide_state=True)
    if steps == (learn.CUT,):
        await incident.ready(room)  # The caller has already booted the disks.
    await incident.state(room)
    for command in steps:
        if command is not learn.CUT:
            await must(room, command)
            await incident.state(room)
    if len(steps) == 2:
        record.update(json.loads(await must(room, COUNT)), stop_first=steps[0] == STOP)
    grade = await room.run(source["passes"], user="root")
    record.update(at=now(), output=grade.output.strip(), code=grade.code)
    if reason := NO_ANSWER.get(grade.code):
        raise EngineError(f"no grade: {reason}")
    record["passes"] = grade.code == 0


def expected(record: Record, kind: str) -> bool:
    if record["name"] in ORDERS:
        return matches(record, kind) and record["passes"] == (record["stop_first"] or kind == "restarted")
    return record["passes"] is False


async def preliminary(
    engine: ApartEngine, group: dict[str, str], source: Record, tests: list[str], evidence: list[Record]
) -> None:
    paths = {name: (move,) for move, name in source["names"].items()} | {"power cut": (learn.CUT,)} | ORDERS
    async with check.captured(engine, group) as point:
        for name in tests:
            record = {"name": name}
            evidence.append(record)
            room = await engine.open(point, keep="files" if name == "power cut" else "whole")
            try:
                if name != "power cut":
                    # Check the wrapper in each guest, even when the setup log is already nonempty.
                    await must(
                        room, "n=$(wc -l < /run/trials); timeout 1 true; test $(wc -l < /run/trials) -gt $n"
                    )
                await trial(room, source, paths[name], record)
            finally:
                await to_the_end(room.close())


def verify(answer: Record, tests: list[Record], fresh: dict[str, Record], source: Record) -> None:
    table = learn.Learned.from_dict(answer).table
    start = table.positions[0]
    if start.passes is not False or start.wins_in != 2:
        raise RuntimeError("unexpected starting grade or repair length")
    singles = {source["names"][move]: table.positions[i].passes for move, i in start.after.items()}
    singles["power cut"] = table.positions[start.after_cut].passes
    for test in tests:
        if test["name"] in singles and test["passes"] != singles[test["name"]]:
            raise RuntimeError("single input disagreed with a copy")
    for name, steps in ORDERS.items():
        after = table.positions[start.after[steps[0]]]
        passing = fresh[name]["trial"]["passes"]
        if table.positions[after.after[steps[1]]].passes != passing:
            raise RuntimeError(f"{name} disagreed with fresh machines")
        if answer["verdicts"][steps[0]] != ("SAFE" if passing else "DANGER"):
            raise RuntimeError(f"unexpected first verdict for {name}")


async def experiment(engine: ApartEngine, source: Record, result: Record, output: Path) -> None:
    plan, salt = draw_plan(source), secrets.token_hex(32)
    result.update(seal=seal(plan, salt), sealed=now(), stage="setup")
    try:
        with recovery(output, plan, salt) as logs:
            print("SHA-256", result["seal"], flush=True)
            save(output, result)
            try:
                await run_draw(engine, source, result, output, plan, salt, logs)
            except BaseException:
                for slot, log in logs.items():
                    log.seek(0)
                    result.setdefault("answers", {}).setdefault(slot, {})["log"] = log.read()
                raise
    finally:
        # Include the opening even if setting up the private directory failed.
        # Only run_draw prints it, after saving both certified answers.
        result.update(plan=plan, salt=salt)
        save(output, result)


async def run_draw(
    engine: ApartEngine,
    source: Record,
    result: Record,
    output: Path,
    plan: Record,
    salt: str,
    logs: dict[str, IO[str]],
) -> None:
    client = engine.one.client
    await engine.rules_known()
    version = await client.cluster.version()
    book = runbook(source)
    check.read(book)
    result.update(build=version.build, rules=version.rules, runbook=book)
    originals: Record = {}
    groups: Groups = {}
    for slot, kind in plan["draw"].items():
        original = originals[slot] = {}
        room = await prepare(engine, source, kind, original)
        groups[slot] = ids(room)
        original["before"] = await inspect(client, groups[slot])
        if any(not member["commands"] for member in original["before"].values()):
            raise RuntimeError("the setup did not register in the log")
    inventory = await things(client)
    result.update(stage="preliminary", preliminary={})
    for slot in plan["slots"]:
        tests = result["preliminary"][slot] = []
        await preliminary(engine, groups[slot], source, plan["tests"][slot], tests)
    for slot, kind in plan["draw"].items():
        if not all(expected(test, kind) for test in result["preliminary"][slot]):
            raise RuntimeError(f"preliminary checks differed for {slot}")
    result.update(preliminary_passed=now(), stage="learning", answers={})
    # The checkpoint on disk still contains just the seal and run metadata.
    for slot in SLOTS:
        await ask(groups[slot], book, result["answers"].setdefault(slot, {}), client, logs[slot])
    save(output, result)
    result.update(opened=now(), plan=plan, salt=salt, originals=originals, stage="verification")
    if seal(plan, salt) != result["seal"]:
        raise RuntimeError("the commitment changed")
    save(output, result)
    print("Opening", plan, salt, flush=True)
    for slot, group in groups.items():
        after = originals[slot]["after"] = await inspect(client, group)
        if after != originals[slot]["before"]:
            raise RuntimeError("an original changed or logged a command after setup")
    result["inventory_unchanged"] = await things(client) == inventory
    if not result["inventory_unchanged"]:
        raise RuntimeError("the worker did not return to its original inventory")
    result.update(verified=now(), fresh={}, stage="fresh")
    save(output, result)
    for kind in KINDS:
        fresh = result["fresh"][kind] = {}
        for name, steps in ORDERS.items():
            item = fresh[name] = {}
            room = await prepare(engine, source, kind, item)
            try:
                item["trial"] = {"name": name}
                await trial(room, source, steps, item["trial"])
            finally:
                await to_the_end(room.close())
    for slot, kind in plan["draw"].items():
        fresh = result["fresh"][kind]
        if not all(expected(item["trial"], kind) for item in fresh.values()):
            raise RuntimeError(f"unexpected fresh result for {kind}")
        verify(result["answers"][slot], result["preliminary"][slot], fresh, source)
    result["stage"] = "cleanup"


async def owner(output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    began = time.monotonic()
    result: Record = dict(
        started=now(), passed=False, run=os.getenv("GITHUB_RUN_ID"), commit=os.getenv("GITHUB_SHA")
    )
    source = source_book()
    login = (os.environ["ROOM_USER"], os.environ["ROOM_TOKEN"])
    one = VirtaxEngine(Shape(memory=384 << 20), at_once=9, credentials=login, keep_clock=True)
    engine = ApartEngine(one, source["machines"], at_once=9)
    check._end_politely()
    try:
        try:
            await experiment(engine, source, result, output)
        except BaseException as error:
            result["error"] = f"{type(error).__name__} {error}"
            save(output, result)
            raise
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
    parser.add_argument("output", type=Path)
    asyncio.run(owner(parser.parse_args().output))
