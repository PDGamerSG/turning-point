"""Rooms as Virtax machines, and moments as Virtax points."""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

import virtax

from .base import TIMED_OUT, EngineError, Keep, Moment, Result, shorten

log = logging.getLogger(__name__)

WAIT = 120.0
"""Seconds we give any single Virtax call. The SDK's own waits have no limit."""


async def limited[T](what: str, call: Awaitable[T], seconds: float = WAIT) -> T:
    try:
        async with asyncio.timeout(seconds):
            return await call
    except TimeoutError as error:
        raise EngineError(f"{what}: no answer in {seconds:.0f} s") from error
    except virtax.VirtaxError as error:
        raise EngineError(f"{what}: {error}") from error


async def retried(what: str, call: Callable[[], Awaitable[Any]], tries: int = 6) -> None:
    """For clean-up: a stopped machine can hold on to its disks for a moment longer."""
    for attempt in range(tries):
        try:
            await limited(what, call(), 30)
            return
        except EngineError as error:
            if attempt == tries - 1:
                log.warning("left behind: %s", error)
                return
            await asyncio.sleep(0.2 * 2**attempt)


def arrived(what: str, arrival: Any) -> str:
    if not isinstance(arrival, virtax.Arrived):
        raise EngineError(f"{what}: {arrival}")
    return arrival.machine.id


@dataclass(frozen=True)
class Shape:
    """How a room is started. A files-only copy must be started in exactly the same way."""

    memory: int = 1 << 30
    cpus: int = 2
    env: Mapping[str, str] | None = None
    command: Sequence[str] | None = None
    args: Sequence[str] | None = None


class VirtaxRoom:
    def __init__(self, engine: VirtaxEngine, machine: str, says: Any) -> None:
        self.engine, self.id, self.says = engine, machine, says

    async def run(self, command: str, *, user: str = "ops", timeout: float = 20) -> Result:
        return await limited("run", self._run(command, user, timeout), timeout + 15)

    async def _run(self, command: str, user: str, timeout: float) -> Result:
        out = bytearray()
        end: Any = None
        started = time.monotonic()
        call = await self.engine.client.inside.exec(
            self.id, ["sh", "-c", command], user=user, timeout=timedelta(seconds=timeout)
        )
        async with call as process:
            await process.end()
            async for word in process:
                if isinstance(word, virtax.Output | virtax.Errors):
                    out += word.bytes
                elif isinstance(word, virtax.Exited | virtax.Signalled):
                    end = word
        text = shorten(out.decode(errors="replace"))
        if isinstance(end, virtax.Exited):
            return Result(end.code, text)
        if isinstance(end, virtax.Signalled):
            late = time.monotonic() - started >= timeout - 0.5
            return Result(TIMED_OUT if late else 128, text)
        raise EngineError("run: the command's end was never told")

    async def save(self, label: str) -> Moment:
        await self.run("sync", user="root")
        began = time.monotonic()
        machine = self.engine.client.machine
        point = await limited("capture", machine.capture(self.id, name=label, labels=self.engine.labels))
        taken = time.monotonic()
        point = await limited("point ready", self.engine.client.point.ready(point))
        if point.failed:
            raise EngineError(f"point {label}: {point.failed}")
        seconds = {"capture": taken - began, "ready": time.monotonic() - began}
        return Moment(point.id, label, seconds, handle=(point, self.says))

    async def hold(self) -> None:
        await limited("pause", self.engine.client.machine.pause(self.id, wait=True))

    async def go(self) -> None:
        await limited("resume", self.engine.client.machine.resume(self.id, wait=True))

    async def close(self) -> None:
        machine = self.engine.client.machine
        await retried("stop", lambda: machine.stop(self.id, force=True, wait=True))
        await retried("remove", lambda: machine.remove(self.id, disks="all"))
        self.engine.rooms.pop(self.id, None)


class VirtaxEngine:
    """Every thing it makes carries one run label, so `close` can sweep up after a crash."""

    def __init__(
        self,
        shape: Shape | None = None,
        *,
        at_once: int = 4,
        credentials: tuple[str, str] | None = None,
        client: virtax.AsyncClient | None = None,
    ) -> None:
        self.client = client or virtax.AsyncClient()
        self.shape = shape or Shape()
        self.credentials = credentials
        self.run_id = uuid.uuid4().hex[:12]
        self.labels = {"turning-point-run": self.run_id}
        self.rooms: dict[str, VirtaxRoom] = {}
        self.at_once = asyncio.Semaphore(at_once)
        self._images: dict[str, Any] = {}
        self._image_lock = asyncio.Lock()

    async def _image(self, image: str) -> Any:
        """Fetch an image once; every room then starts from its own copy of that disk."""
        async with self._image_lock:
            if image not in self._images:
                call = self.client.image.oci(image, credentials=self.credentials, labels=self.labels)
                self._images[image] = await limited(f"image {image}", call, 600)
            return self._images[image]

    async def start(self, image: str) -> VirtaxRoom:
        made = await self._image(image)
        disk = await limited("disk copy", self.client.disk.copy(made.disk, labels=self.labels, wait=True))
        return await self._boot(disk.id, made.says)

    async def _boot(self, disk: str, says: Any) -> VirtaxRoom:
        shape = self.shape
        arrival = await limited(
            "start",
            self.client.machine.create(
                virtax.FromOci(disk=disk, says=says),
                cpus=shape.cpus,
                memory=shape.memory,
                env=shape.env,
                command=shape.command,
                args=shape.args,
                labels=self.labels,
                wait=True,
            ),
        )
        return self._room(arrived("start", arrival), says)

    def _room(self, machine: str, says: Any) -> VirtaxRoom:
        room = VirtaxRoom(self, machine, says)
        self.rooms[machine] = room
        return room

    async def open(self, moment: Moment, *, keep: Keep = "whole") -> VirtaxRoom:
        point, says = moment.handle
        boot = next(one.disk for one in point.disks if one.name == "boot")
        disk = await limited("disk copy", self.client.disk.copy(boot, labels=self.labels, wait=True))
        if keep == "files":
            return await self._boot(disk.id, says)
        create = self.client.machine.create(
            virtax.FromPoint(point=point.id, disk=disk.id), labels=self.labels, wait=True
        )
        return self._room(arrived("copy", await limited("copy", create)), says)

    async def drop(self, moment: Moment) -> None:
        await retried("drop point", lambda: self.client.point.remove(moment.id))

    async def close(self) -> None:
        for room in list(self.rooms.values()):
            await room.close()
        client = self.client
        for machine in await limited("list machines", client.machine.list(labels=self.labels)):
            await retried("stop", lambda m=machine: client.machine.stop(m.id, force=True, wait=True))
            await retried("remove", lambda m=machine: client.machine.remove(m.id, disks="all"))
        for point in await limited("list points", client.point.list(labels=self.labels)):
            await retried("drop point", lambda p=point: client.point.remove(p.id))
        for disk in await limited("list disks", client.disk.list(labels=self.labels)):
            await retried("remove disk", lambda d=disk: client.disk.remove(d.id))
