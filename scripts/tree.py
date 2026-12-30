"""What does a search tree of live machines cost on one host, and how sure are its answers? No AI involved.

    tree.py cost     one saved room: 1, 8, 32 and as many whole copies as fit, with and without a network of
                     its own for each copy, then copies of copies of copies
    tree.py noise    the same command from the same saved moment, many times: does it end in the same state?

Memory is read from the host's kernel and from Virtax's own host module (`held`, a read-only question). It is
never what the machines were promised.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import platform
import random
import statistics
import struct
import subprocess
import sys
import time
from collections import Counter, defaultdict
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import asdict, dataclass, replace
from functools import partial
from itertools import pairwise
from pathlib import Path
from typing import Any

import virtax

from turning_point import problems
from turning_point.engine import Engine, EngineError, Moment, Room
from turning_point.engine.virtax import Shape, VirtaxEngine, VirtaxRoom, arrived, limited, removed, usable
from turning_point.solve import Incident, State, fingerprint
from turning_point.stats import wilson
from turning_point.tasks import incident

MIB = 1 << 20
ENOUGH_FREE = 1024
"""MiB. Below this we stop opening copies ourselves, before the kernel starts ending programs."""

TOO_SLOW = 30
"""Seconds from asking for a copy to its first answer. Beyond this, more copies only make a search slower."""

HELD = struct.Struct("=5Q")
HELD_CALL = 3 << 30 | HELD.size << 16 | ord("x") << 8 | 12
"""_IOWR('x', 12, struct held) of Virtax's worker/kernel/src/abi.rs, ABI 2. It only counts."""
ASK_MODULE = (
    "import fcntl; f = open('/dev/virtax-control', 'r+b', 0); b = bytearray({size}); "
    "fcntl.ioctl(f, {call}, b); print(b.hex())"
)
ABI = Path("/sys/module/virtax_host/parameters/abi")


COUNTED = ("layers", "regions", "vmms", "links", "pool")
"""What must be as it was once copies are gone. Free memory proves nothing, so it is not here."""


# What the host says


@dataclass(frozen=True)
class Reading:
    available: float
    """MiB the kernel could still hand out."""
    held: float
    """MiB of machines' memory that Virtax's host module holds, shared pages counted once."""
    put_away: float
    layers: int
    """Memory layers in the host module: one for every point it still holds, and one for every machine."""
    regions: int
    vmms: int
    """Running machine processes, with the few that Virtax keeps started in advance."""
    links: int
    """Network devices of the host. A machine on a network has one here."""
    pool: float
    """MiB of the storage pool that disks and saved memory take."""


def module() -> dict[str, int]:
    if (abi := ABI.read_text().strip()) != "2":
        raise EngineError(f"the host module speaks ABI {abi}, and we only know 2")
    program = ASK_MODULE.format(size=HELD.size, call=HELD_CALL)
    done = subprocess.run(
        ["sudo", "-n", "/usr/bin/python3", "-c", program], capture_output=True, text=True, check=True
    )
    names = ("in_memory", "put_away", "room", "layers", "regions")
    return dict(zip(names, HELD.unpack(bytes.fromhex(done.stdout.strip())), strict=True))


def available_mib() -> float:
    lines = dict(line.split(":") for line in Path("/proc/meminfo").read_text().splitlines())
    return int(lines["MemAvailable"].split()[0]) / 1024


def vmm_count() -> int:
    count = 0
    for name in Path("/proc").glob("[0-9]*/comm"):
        try:
            count += name.read_text().strip() == "virtax-vmm"
        except OSError:
            continue  # it ended while we looked
    return count


async def pool_mib(client: virtax.AsyncClient) -> float:
    return sum(one.used for one in (await limited("pool", client.cluster.pool())).volumes) / MIB


async def read(client: virtax.AsyncClient) -> Reading:
    said = await asyncio.to_thread(module)
    return Reading(
        available=round(available_mib(), 1),
        held=round(said["in_memory"] / MIB, 1),
        put_away=round(said["put_away"] / MIB, 1),
        layers=said["layers"],
        regions=said["regions"],
        vmms=vmm_count(),
        links=len(list(Path("/sys/class/net").iterdir())),
        pool=round(await pool_mib(client), 1),
    )


async def quiet(client: virtax.AsyncClient, seconds: float = 30) -> Reading:
    """The reading once the counts stand still, or the last one."""
    limit = time.monotonic() + seconds
    before = await read(client)
    while time.monotonic() < limit:
        await asyncio.sleep(1.5)
        now = await read(client)
        if all(getattr(now, name) == getattr(before, name) for name in COUNTED) and (
            abs(now.held - before.held) < 2
        ):
            return now
        before = now
    return before


# Copies


@dataclass(frozen=True)
class Times:
    """Seconds, one after the other."""

    disk: float
    """Copy the saved disk."""
    network: float
    """Make a private network for this copy. Zero when the machine has no net device."""
    start: float
    """Until the cluster says that the machine runs."""
    answer: float
    """Until a program inside has answered a question about work that only lives in its memory."""


@dataclass
class Copy:
    room: VirtaxRoom
    times: Times


class Tree:
    def __init__(self, engine: VirtaxEngine, look: str, alive: str) -> None:
        self.engine, self.client = engine, engine.client
        self.look, self.alive = look, alive
        self.spare: set[str] = set()
        """Disks we copied. Not every one of them gets a machine."""

    async def ask(self, room: Room, tries: int = 5) -> bool:
        """Is the work alive? On a crowded host a service can be too slow to tell, which is not a no."""
        for _ in range(tries):
            done = await room.run(self.look, timeout=60)
            if done.code == 0:
                return self.alive in done.output
        raise EngineError(f"no answer from inside after {tries} tries: {done.output[-200:]}")

    async def open(self, moment: Moment, *, egress: bool = False) -> Copy:
        """As the engine does it, but timed step by step, and a refusal is an answer and not waited out."""
        await self.engine.places.acquire()
        try:
            point, shape = moment.handle
            boot = next(one.disk for one in point.disks if one.name == "boot")
            marks = [time.monotonic()]
            made = await limited(
                "disk copy", self.client.disk.copy(boot, labels=self.engine.labels, wait=True)
            )
            self.spare.add(made.id)
            marks.append(time.monotonic())
            network, devices = None, None
            if shape.nets:
                call = self.client.network.create(labels=self.engine.labels)
                network = (await limited("network", call)).id
                devices = [virtax.NetDevice(network=network, name=name, egress=egress) for name in shape.nets]
            marks.append(time.monotonic())
            came = await limited(
                "start",
                self.client.machine.create(
                    virtax.FromPoint(point=point.id, disk=usable("disk copy", made).id),
                    devices=devices,
                    labels=self.engine.labels,
                    wait=True,
                ),
            )
            marks.append(time.monotonic())
            room = VirtaxRoom(self.engine, arrived("start", came), shape, network)
        except BaseException:
            self.engine.places.release()
            raise
        try:
            if not await self.ask(room):
                raise EngineError("a whole copy has lost the work that was in memory")
        except EngineError as error:
            why = await self.ended(room.id)
            await room.close()
            raise EngineError(f"{reason(error)}{f'; the machine ended: {why}' if why else ''}") from None
        except BaseException:
            await room.close()
            raise
        marks.append(time.monotonic())
        return Copy(room, Times(*(round(b - a, 3) for a, b in pairwise(marks))))

    async def ended(self, machine: str) -> str | None:
        """Why a machine that nobody stopped runs no more, in the cluster's own words. None: it runs."""
        try:
            now = await limited("get", self.client.machine.get(machine))
        except EngineError as error:
            return str(error)
        if now.phase == "running":
            return None
        return now.called_off.why if now.called_off else f"no reason given, it is {now.phase}"

    async def dead(self, copies: Sequence[Copy]) -> list[str]:
        found = await asyncio.gather(*(self.ended(one.room.id) for one in copies))
        return [why for why in found if why]

    async def stuck(self, copies: Sequence[Copy]) -> list[str]:
        """Take away machines that never came to run, and disks made for them. Answers why they waited."""
        ours = {one.room.id for one in copies}
        mine = self.engine.labels
        waiting = [
            one for one in await limited("list", self.client.machine.list(labels=mine)) if one.id not in ours
        ]
        for one in waiting:
            await self.engine.remove_machine(one.id)
        used = {
            device.disk
            for one in await limited("list", self.client.machine.list(labels=mine))
            for device in one.shape.devices
            if hasattr(device, "disk")
        }
        kept = {one.room.network for one in copies}
        for network in await limited("list", self.client.network.list(labels=mine)):
            if network.id not in kept:
                await self.engine.remove_network(network.id)
        for disk in await limited("list", self.client.disk.list(labels=mine)):
            if disk.id in self.spare and disk.id not in used:
                await removed("remove disk", partial(self.client.disk.remove, disk.id))
        return [one.waiting or f"no reason given, it is {one.phase}" for one in waiting]

    async def close(self, copies: Sequence[Copy], clean: Reading) -> dict[str, Any]:
        """Throw copies away. Then wait until the host is as it was, and say what is left if it is not."""
        began = time.monotonic()
        await asyncio.gather(*(one.room.close() for one in copies))
        closed = time.monotonic() - began
        now = await read(self.client)
        while left(clean, now) and time.monotonic() - began < 60:
            await asyncio.sleep(0.5)
            now = await read(self.client)
        return {
            "close_s": round(closed, 2),
            "clean_s": round(time.monotonic() - began, 2),
            "left": left(clean, now),
        }


def left(clean: Reading, now: Reading) -> dict[str, float]:
    """What is still there that was not there before."""
    more = {name: getattr(now, name) - getattr(clean, name) for name in COUNTED}
    return {name: round(count, 1) for name, count in more.items() if count > 0}


def reason(error: EngineError) -> str:
    """The API's own failure with its figures, where there is one. Its sentence alone leaves them out."""
    failure = getattr(error.__cause__, "failure", None)
    return f"{error}: {failure!r}" if failure else str(error)


def spread(copies: Sequence[Copy]) -> dict[str, float]:
    out = {}
    for name in ("disk", "network", "start", "answer"):
        seen = [getattr(one.times, name) for one in copies]
        out |= {f"{name}_p50": round(statistics.median(seen), 3), f"{name}_max": round(max(seen), 3)}
    whole = [sum(asdict(one.times).values()) for one in copies]
    return out | {
        "asked_to_answer_p50": round(statistics.median(whole), 3),
        "asked_to_answer_max": round(max(whole), 3),
    }


def each(clean: Reading, now: Reading, opened: int) -> dict[str, float]:
    """A machine that has ended holds no memory any more, but its disk still has its place in the pool."""
    alive = max(1, now.regions - clean.regions)
    return {
        "host_mib_each": round((clean.available - now.available) / alive, 1),
        "held_mib_each": round((now.held + now.put_away - clean.held - clean.put_away) / alive, 1),
        "pool_mib_each": round((now.pool - clean.pool) / max(1, opened), 1),
    }


async def fan(tree: Tree, moment: Moment, count: int) -> dict[str, Any]:
    """`count` copies of one moment, all asked for at once."""
    clean = await quiet(tree.client)
    began = time.monotonic()
    found = await asyncio.gather(*(tree.open(moment) for _ in range(count)), return_exceptions=True)
    wall = time.monotonic() - began
    copies = [one for one in found if isinstance(one, Copy)]
    refused = [reason(one) for one in found if isinstance(one, EngineError)]
    if wrong := [one for one in found if isinstance(one, BaseException) and not isinstance(one, EngineError)]:
        raise wrong[0]
    row: dict[str, Any] = {"asked": count, "open": len(copies), "all_answered_s": round(wall, 2)}
    if copies:
        now = await quiet(tree.client)
        row |= spread(copies) | each(clean, now, len(copies))
        row |= {"reading": asdict(now), "ended_by_themselves": await tree.dead(copies)}
    if refused:
        row |= {"refused": refused[0], "never_ran": await tree.stuck(copies)}
    return row | await tree.close(copies, clean)


async def most(tree: Tree, moment: Moment, at_once: int = 8, limit: int = 400) -> dict[str, Any]:
    """Open copies until Virtax refuses one or the host is nearly full. Then ask every one of them again.

    A copy that fails for another reason than a lack of room is written down, and we go on.
    """
    clean = await quiet(tree.client)
    copies: list[Copy] = []
    waves: list[dict[str, Any]] = []
    failed: list[str] = []
    why = None
    while why is None:
        found = await asyncio.gather(*(tree.open(moment) for _ in range(at_once)), return_exceptions=True)
        new = [one for one in found if isinstance(one, Copy)]
        errors = [one for one in found if isinstance(one, BaseException)]
        if odd := [one for one in errors if not isinstance(one, EngineError)]:
            raise odd[0]
        full = [one for one in errors if isinstance(one.__cause__, virtax.Exhausted)]
        failed += [reason(one) for one in errors if one not in full]
        copies += new
        if new:
            waves.append({"open": len(copies), "free_mib": round(available_mib())} | spread(new))
        if full:
            why = reason(full[0])
        elif not new:
            why = f"a whole wave failed: {failed[-1]}"
        elif waves[-1]["asked_to_answer_p50"] > TOO_SLOW:
            why = f"we stopped when a new copy took more than {TOO_SLOW} s to answer"
        elif available_mib() < ENOUGH_FREE:
            why = f"we stopped with less than {ENOUGH_FREE} MiB free on the host"
        elif len(copies) >= limit:
            why = f"we stopped at {limit} copies"
    waited = await tree.stuck(copies)
    now = await quiet(tree.client)
    began = time.monotonic()
    answers = await asyncio.gather(*(tree.ask(one.room) for one in copies), return_exceptions=True)
    row = {
        "open": len(copies),
        "stopped_by": why,
        "never_ran": waited,
        "failed_at_the_start": failed,
        "ended_by_themselves": await tree.dead(copies),
        "still_answer": sum(one is True for one in answers),
        "all_asked_again_s": round(time.monotonic() - began, 2),
        "waves": waves,
        "reading": asdict(now),
    }
    row |= each(clean, now, len(copies))
    return row | await tree.close(copies, clean)


async def leaks(tree: Tree, moment: Moment) -> dict[str, bool]:
    """Can a copy reach the internet? One with egress switched on shows that the question means something."""
    call = "import socket; socket.create_connection(('1.1.1.1', 443), 5).close()"
    out = {}
    for name, egress in (("egress_off", False), ("egress_on", True)):
        copy = await tree.open(moment, egress=egress)
        try:
            done = await copy.room.run(f'/usr/bin/python3 -c "{call}"', user="root", timeout=15)
            out[name] = done.code == 0
        finally:
            await copy.room.close()
    return out


TRAIL = "cat /run/trail; echo /; cat /var/tmp/trail"


async def chain(tree: Tree, moment: Moment, move: str, marks: Sequence[int]) -> dict[str, Any]:
    """Copy a copy of a copy. At each step: open, make a mark in memory and on disk, run `move`, save, close.

    Every moment is kept, as a search keeps them. At each depth in `marks` two copies are opened on a host
    with no other machine: the first has to bring back all memory layers below it, the second shares them.
    """
    links: list[dict[str, Any]] = []
    looked: list[dict[str, Any]] = []
    saved: list[Moment] = []
    out: dict[str, Any] = {"move": move, "links": links, "depths": looked}
    tree = Tree(tree.engine, tree.look, "")  # the first `move` ends the work that `alive` asks about
    clean = await quiet(tree.client)
    at = moment
    failed: list[str] = []

    async def insist[T](what: str, step: Callable[[], Awaitable[T]], tries: int = 3) -> T:
        """A copy that ends by itself costs a try, as it would in a search, and not the whole chain."""
        for left in reversed(range(tries)):
            try:
                return await step()
            except EngineError as error:
                failed.append(f"{what}: {reason(error)}")
                if not left:
                    raise
        raise AssertionError("unreachable")

    try:
        for depth in range(1, max(marks) + 1):
            at, row = await insist(f"depth {depth}", partial(link, tree, at, depth, move))
            saved.append(at)
            links.append(row)
            if depth in marks:
                looked.append(await insist(f"look at {depth}", partial(visit, tree, at, depth, clean)))
                print("depth", json.dumps(looked[-1]), flush=True)
    except EngineError:
        out["stopped_by"] = failed[-1]
    out["failed_tries"] = failed
    began = time.monotonic()
    await asyncio.gather(*(tree.engine.drop(one) for one in saved))
    out["drop_all_s"] = round(time.monotonic() - began, 2)
    out |= await tree.close([], clean)
    return out


async def link(tree: Tree, at: Moment, depth: int, move: str) -> tuple[Moment, dict[str, Any]]:
    copy = await tree.open(at)
    room = copy.room
    try:
        began = time.monotonic()
        mark = f"echo {depth} | tee -a /run/trail >> /var/tmp/trail && {move}"
        if (done := await room.run(mark, user="root", timeout=60)).code:
            raise EngineError(f"depth {depth}: {done}")
        moved = time.monotonic() - began
        await room.flush()
        await room.hold()
        saved = await room.save(f"depth-{depth}")
    finally:
        closing = time.monotonic()
        await room.close()
    seconds = {name: round(value, 3) for name, value in saved.seconds.items()}
    done_in = {"move": round(moved, 3), "close": round(time.monotonic() - closing, 3)}
    return saved, {"depth": depth} | asdict(copy.times) | seconds | done_in


async def visit(tree: Tree, moment: Moment, depth: int, clean: Reading) -> dict[str, Any]:
    alone = await quiet(tree.client)
    trail = "\n".join(map(str, range(1, depth + 1)))
    copies: list[Copy] = []
    try:
        copies.append(await tree.open(moment))
        one = await quiet(tree.client)
        copies.append(await tree.open(moment))
        two = await quiet(tree.client)
        told = [(await copy.room.run(TRAIL, user="root")).output.strip() for copy in copies]
    finally:
        closed = await tree.close(copies, alone)
    first, second = copies
    return {
        "depth": depth,
        "remembers_every_step": all(one == f"{trail}\n/\n{trail}" for one in told),
        "layers_when_nothing_runs": alone.layers,
        "pool_mib_all_moments": round(alone.pool - clean.pool, 1),
        "first": asdict(first.times)
        | {
            "held_mib": round(one.held + one.put_away - alone.held - alone.put_away, 1),
            "host_mib": round(alone.available - one.available, 1),
            "layers": one.layers - alone.layers,
        },
        "second": asdict(second.times)
        | {
            "held_mib": round(two.held + two.put_away - one.held - one.put_away, 1),
            "host_mib": round(one.available - two.available, 1),
        },
    } | closed


async def cost(engine: VirtaxEngine, given: argparse.Namespace) -> dict[str, Any]:
    seed = next(one for one in range(8) if problems.solution_kind(problems.make("export_job", one)) == "live")
    problem = problems.make("export_job", seed)
    armed = problem.spec["arm"]
    client = engine.client
    empty = await quiet(client)
    report: dict[str, Any] = {
        "settings": given.label,
        "host": {
            "kernel": platform.release(),
            "processors": os.cpu_count(),
            "processor": processor(),
        },
        "room_mib": engine.shape.memory // MIB,
        "empty": asdict(empty),
    }
    root = await prepare(engine, problem, given.image, report)
    report["saved"] = asdict(await quiet(client))
    # The same room once more, with a net device. Its copies get a network each, which lets nothing out.
    wired = VirtaxEngine(
        replace(engine.shape, nets=("eth0",)),
        at_once=given.rooms,
        credentials=engine.credentials,
        client=client,
        run_id=engine.labels["turning-point-run"],
    )
    linked = await prepare(wired, problem, given.image)
    alive = f"paused at row {armed['pause_at']}"
    tree, private = Tree(engine, "batches list", alive), Tree(wired, "batches list", alive)
    report["reaches_the_internet"] = await leaks(private, linked)
    print(json.dumps(report), flush=True)
    report["fan"] = []
    for count in given.fan:
        for _ in range(given.rounds):
            for name, trunk, moment in (("none", tree, root), ("private", private, linked)):
                report["fan"].append({"network": name} | await fan(trunk, moment, count))
                print("fan", json.dumps(report["fan"][-1]), flush=True)
    for name, trunk, moment in (("most", tree, root), ("most_private", private, linked)):
        report[name] = await most(trunk, moment)
        print(name, json.dumps(report[name]), flush=True)
    if given.depths:
        report["chain"] = await chain(tree, root, f"svc restart {armed['service']}", given.depths)
    for moment in (root, linked):
        await engine.drop(moment)
    # Asked last: a worker that has just started again takes a while to tell its new settings.
    worker = next(one for one in (await client.cluster.nodes()).members if one.kind == "worker")
    report["worker"] = {
        "memory_mib": round((worker.memory_total or 0) / MIB),
        "overcommit": worker.overcommit,
        "put_away_room_mib": round((worker.put_away_room or 0) / MIB),
    }
    return report


async def prepare(
    engine: VirtaxEngine, problem: problems.Problem, image: str, report: dict[str, Any] | None = None
) -> Moment:
    """An armed room, saved once and closed. With a report, it then runs on and is saved a few times more."""
    room = await engine.start(image)
    try:
        await problems.arm(room, problem)
        await room.flush()
        if report is not None:
            report["one_room"] = asdict(await quiet(engine.client))
        await room.hold()
        root = await room.save("root")
        if report is None:
            return root
        await room.go()
        again = [await room.save(f"again-{one}") for one in range(5)]
        report["first_save"] = {name: round(value, 3) for name, value in root.seconds.items()}
        report["later_saves"] = {
            name: round(statistics.median(one.seconds[name] for one in again), 3) for name in root.seconds
        }
        for one in again:
            await engine.drop(one)
        return root
    finally:
        await room.close()


def processor() -> str:
    for line in Path("/proc/cpuinfo").read_text().splitlines():
        if line.startswith("model name"):
            return line.split(":", 1)[1].strip()
    return "unknown"


# The same command, many times

NOTHING, CUT = "(nothing)", "(power cut)"


async def noise(engine: Engine, one: Incident, copies: int, dice: random.Random) -> dict[str, dict[str, Any]]:
    """For every command: how often did each state come out? Shuffled, so no command gets a quiet hour."""
    room = await engine.start(one.image)
    try:
        await one.ready(room)
        await one.arm(room)
        await one.state(room)
        await room.flush()
        await room.hold()
        moment = await room.save(f"{one.name}-noise")
    finally:
        await room.close()
    jobs = [move for move in (NOTHING, CUT, *one.moves) for _ in range(copies)]
    dice.shuffle(jobs)
    try:
        found = await asyncio.gather(*(outcome(engine, one, moment, move) for move in jobs))
    finally:
        await engine.drop(moment)
    seen: dict[str, list[State | str]] = defaultdict(list)
    for move, state in zip(jobs, found, strict=True):
        seen[move].append(state)
    return {move: tally(seen[move]) for move in (NOTHING, CUT, *one.moves)}


async def outcome(engine: Engine, one: Incident, moment: Moment, move: str) -> State | str:
    """The state that one copy ends in. Text says why there is none: the machinery failed, not the command."""
    try:
        room = await engine.open(moment, keep="files" if move == CUT else "whole")
        try:
            if move == CUT:
                await one.ready(room)
            elif move != NOTHING:
                await room.run(move, user=one.user, timeout=one.move_seconds)
            return await one.state(room)
        finally:
            await room.close()
    except EngineError as error:
        return str(error)


def tally(found: Sequence[State | str]) -> dict[str, Any]:
    states = {fingerprint(one): one for one in found if not isinstance(one, str)}
    counts = Counter(fingerprint(one) for one in found if not isinstance(one, str)).most_common()
    errors = [one for one in found if isinstance(one, str)]
    row: dict[str, Any] = {"copies": len(found), "states": [count for _, count in counts]}
    if len(counts) > 1:
        usual = states[counts[0][0]]
        row["differences"] = [differences(usual, states[key])[:6] for key, _ in counts[1:4]]
    if errors:
        row["no_result"] = {"count": len(errors), "first": errors[0][:300]}
    return row


def differences(one: Any, other: Any, path: str = "") -> list[str]:
    if isinstance(one, dict) and isinstance(other, dict):
        keys = sorted(one.keys() | other.keys())
        return [line for key in keys for line in differences(one.get(key), other.get(key), f"{path}/{key}")]
    if isinstance(one, list) and isinstance(other, list) and len(one) == len(other):
        pairs = enumerate(zip(one, other, strict=True))
        return [line for at, (a, b) in pairs for line in differences(a, b, f"{path}/{at}")]
    return [] if one == other else [f"{path}: {str(one)[:120]} | {str(other)[:120]}"]


def noise_table(rows: dict[str, dict[str, dict[str, Any]]]) -> str:
    lines = [
        "| Incident | Command | Copies | Same state | Other states | No result |",
        "|---|---|---|---|---|---|",
    ]
    ended = other = 0
    for name, moves in rows.items():
        for move, row in moves.items():
            states = row["states"] or [0]
            ended, other = ended + sum(states), other + sum(states[1:])
            failed = row.get("no_result", {}).get("count", 0)
            lines.append(
                f"| {name} | `{move}` | {row['copies']} | {states[0]} | {sum(states[1:])} | {failed} |"
            )
    low, high = wilson(other, ended)
    lines.append(f"\n{other} of {ended} copies ended in another state (95% range {low:.2%} to {high:.2%}).")
    return "\n".join(lines)


# Running it


async def run_cost(engine: VirtaxEngine, given: argparse.Namespace) -> bool:
    report = await cost(engine, given)
    write(given.out / f"cost-{given.label}.json", report)
    rows = [*report["fan"], report["most"], report["most_private"], report.get("chain", {})]
    depths = report.get("chain", {}).get("depths", [])
    whole = all(one["remembers_every_step"] for one in depths)
    shut = not report["reaches_the_internet"]["egress_off"]
    return whole and shut and not any(one.get("left") for one in [*rows, *depths])


async def run_noise(engine: VirtaxEngine, given: argparse.Namespace) -> bool:
    rows = {}
    for family in given.families:
        for seed in given.seeds:
            one = incident(problems.make(family, seed), given.image)
            began = time.monotonic()
            rows[one.name] = await noise(engine, one, given.copies, random.Random(seed))
            print(one.name, f"{time.monotonic() - began:.0f} s", flush=True)
            write(given.out / f"noise-{'-'.join(given.families)}.json", rows)
    print(noise_table(rows))
    return all(row["states"] for moves in rows.values() for row in moves.values())


def write(path: Path, report: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=1) + "\n")


async def main() -> int:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("--image", default=os.environ.get("ROOM_IMAGE"), required="ROOM_IMAGE" not in os.environ)
    ask.add_argument("--out", type=Path, default=Path("runs/depth"))
    parts = ask.add_subparsers(required=True)
    one = parts.add_parser("cost")
    one.add_argument("--label", default="default", help="the cluster's settings, for the report")
    one.add_argument("--fan", type=int, nargs="*", default=[1, 8, 32])
    one.add_argument("--rounds", type=int, default=3)
    one.add_argument("--depths", type=int, nargs="*", default=[1, 4, 8, 16])
    one.set_defaults(run=run_cost, rooms=1000)
    two = parts.add_parser("noise")
    two.add_argument("--families", nargs="*", default=list(problems.FAMILIES))
    two.add_argument("--seeds", type=int, nargs="*", default=[0, 1])
    two.add_argument("--copies", type=int, default=60)
    two.add_argument("--rooms", type=int, default=12)
    two.set_defaults(run=run_noise)
    given = ask.parse_args()

    login = (os.environ["ROOM_USER"], os.environ["ROOM_TOKEN"]) if "ROOM_TOKEN" in os.environ else None
    engine = VirtaxEngine(Shape(memory=384 * MIB), at_once=given.rooms, credentials=login)
    try:
        good = await given.run(engine, given)
    finally:
        await engine.close()
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
