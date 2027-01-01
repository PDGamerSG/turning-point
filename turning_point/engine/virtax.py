"""Rooms as Virtax machines, and moments as Virtax points."""

from __future__ import annotations

import asyncio
import logging
import math
import shlex
import time
import uuid
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import timedelta
from functools import partial
from typing import Any

import virtax

from .base import OUTPUT_LIMIT, TIMED_OUT, EngineError, Keep, Moment, Result, ended, shorten

log = logging.getLogger(__name__)

WAIT = 120.0
"""Seconds we give any single Virtax call. The SDK's own waits have no limit."""

KILLED = 137


async def limited[T](what: str, call: Awaitable[T], seconds: float = WAIT) -> T:
    try:
        async with asyncio.timeout(seconds):
            return await call
    except TimeoutError as error:
        raise EngineError(f"{what}: no answer in {seconds:.0f} s") from error
    except virtax.VirtaxError as error:
        raise EngineError(f"{what}: {error}") from error


ADDRESS = "VIRTAX_API is a bare address such as 10.0.0.5, without http://, and VIRTAX_API_KEY its key"


def is_missing(error: BaseException) -> bool:
    return isinstance(error.__cause__, virtax.Missing)


async def removed(what: str, call: Callable[[], Awaitable[Any]], tries: int = 7) -> Any:
    """Ask until it is gone. A stopped machine can hold on to its disks for a moment longer.

    Answers None when it was already gone, and raises EngineError when it will not go.
    """
    for attempt in range(tries):
        try:
            return await limited(what, call(), 30)
        except EngineError as error:
            if is_missing(error):
                return None
            if attempt == tries - 1:
                raise
            await asyncio.sleep(0.1 * 2**attempt)


async def with_room(start: Callable[[], Awaitable[Any]], seconds: float = 90) -> Any:
    """A full worker is no failure: others are about to leave it. Wait for that, but not for ever."""
    limit = time.monotonic() + seconds
    while True:
        try:
            return await limited("start", start())
        except EngineError as error:
            if not isinstance(error.__cause__, virtax.Exhausted) or time.monotonic() > limit:
                raise
        await asyncio.sleep(1)


def arrived(what: str, arrival: Any) -> str:
    if not isinstance(arrival, virtax.Arrived):
        raise EngineError(f"{what}: {arrival}")
    return arrival.machine.id


def usable(what: str, disk: Any) -> Any:
    if disk.failed:
        raise EngineError(f"{what}: {disk.failed}")
    return disk


@dataclass(frozen=True)
class Shape:
    """How a room is started. A files-only copy is started in exactly the same way."""

    memory: int = 512 << 20
    cpus: int = 1
    env: Mapping[str, str] | None = None
    command: Sequence[str] | None = None
    args: Sequence[str] | None = None
    workdir: str | None = None
    user: str | None = None
    stop_signal: str | None = None
    when_it_ends: str | None = None
    env_from: Sequence[str] | None = None
    files: Sequence[Any] | None = None
    services: Sequence[Any] | None = None
    nets: tuple[str, ...] = ()
    """Names of its net devices. A copy gets them too, but on a network of its own that lets nothing out."""
    blocks: tuple[tuple[str, str | None], ...] = ()
    """Further disks, by name, and where they are mounted."""


class Tail:
    """The start and the end of a command's output, however much it writes."""

    def __init__(self, room: int = 4 * OUTPUT_LIMIT) -> None:
        self.room, self.head, self.tail, self.lost = room, bytearray(), bytearray(), 0

    def add(self, more: bytes) -> None:
        space = self.room - len(self.head)
        self.head += more[:space]
        self.tail += more[space:]
        if (extra := len(self.tail) - self.room) > 0:
            del self.tail[:extra]
            self.lost += extra

    def text(self) -> str:
        gap = f"\n... [{self.lost} bytes left out] ...\n".encode() if self.lost else b""
        return shorten(bytes(self.head + gap + self.tail).decode(errors="replace"))


class VirtaxRoom:
    """One machine. It holds one of the engine's places until it is closed."""

    def __init__(self, engine: VirtaxEngine, machine: str, shape: Shape, network: str | None = None) -> None:
        self.engine, self.id, self.shape, self.network = engine, machine, shape, network
        self.closed = False
        self.name = ""
        """What the machine calls itself, if asked for. `flush` asks: a held machine cannot answer."""

    async def run(self, command: str, *, user: str = "ops", timeout: float = 20) -> Result:
        # The limit is kept inside the machine, so a command that ran too long and a call that broke
        # can be told apart.
        guarded = f"exec timeout -k 1 {timeout:g} sh -c {shlex.quote(command)}"
        result = await limited("run", self._run(guarded, user, timeout + 10, timeout), timeout + 20)
        if result is not None:
            return result
        # Something killed even the guard. If the machine still answers, the command did it to itself.
        alive = await limited("run", self._run("exit 0", "root", 5), 15)
        if alive is None or alive.code != 0:
            raise EngineError("run: the machine stopped answering")
        return Result(KILLED, "Killed")

    async def _run(self, command: str, user: str, timeout: float, limit: float = math.inf) -> Result | None:
        """`limit` is that of the guard in the command. None: a signal ended it before that."""
        out, end, began = Tail(), None, time.monotonic()
        call = await self.engine.client.inside.exec(
            self.id, ["sh", "-c", command], user=user, timeout=timedelta(seconds=math.ceil(timeout))
        )
        async with call as process:
            await process.end()
            async for word in process:
                if isinstance(word, virtax.Output | virtax.Errors):
                    out.add(word.bytes)
                elif isinstance(word, virtax.Exited | virtax.Signalled):
                    end = word
        if isinstance(end, virtax.Exited | virtax.Signalled):
            code = end.code if isinstance(end, virtax.Exited) else KILLED
            code = ended(code, time.monotonic() - began, limit)
            if isinstance(end, virtax.Signalled) and code != TIMED_OUT:
                return None
            text = out.text()
            return Result(code, text + "\n[stopped: time limit]" if code == TIMED_OUT else text)
        raise EngineError("run: the command's end was never told")

    async def save(self, label: str) -> Moment:
        point, seconds = await self.engine.capture(self.id, label)
        if self.name:
            self.engine.names[point.id] = self.name
        return Moment(point.id, label, seconds, handle=(point, self.shape))

    async def _name(self) -> str:
        done = await self.run("hostname", user="root")
        if done.code != 0 or not done.output.strip():
            raise EngineError(f"hostname: {done}")
        return done.output.strip()

    async def flush(self) -> None:
        if (done := await self.run("sync", user="root")).code != 0:
            raise EngineError(f"sync: {done}")
        if self.engine.same_name:
            self.name = await self._name()

    async def hold(self) -> None:
        arrived("pause", await limited("pause", self.engine.client.machine.pause(self.id, wait=True)))

    async def go(self, tries: int = 7) -> None:
        for attempt in range(tries):
            try:
                resume = self.engine.client.machine.resume(self.id, wait=True)
                arrived("resume", await limited("resume", resume))
                return
            except EngineError as error:
                why = getattr(error.__cause__, "failure", None)
                if not isinstance(why, virtax.WrongPhase):
                    raise
                # Seen now and then on slow machines, right after a pause that was answered. Virtax says to
                # ask again when a machine is between two phases. Any other phase is a finding, and is told.
                told = f"resume: the machine is {why.phase}, on its way to {why.toward or 'nothing else'}"
                if why.toward != "paused" or attempt == tries - 1:
                    raise EngineError(told) from error
                log.warning("%s; asked again", told)
                await asyncio.sleep(0.1 * 2**attempt)

    async def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        try:
            await self.engine.remove_machine(self.id)
            if self.network:
                await self.engine.remove_network(self.network)
        except EngineError as error:
            log.warning("left for the final sweep: %s", error)
        finally:
            self.engine.places.release()


class Visit(VirtaxRoom):
    """Somebody else's machine. Nothing here may change whether it runs."""

    async def _refuse(self) -> None:
        raise EngineError(f"{self.id} is not ours to hold, save or stop")

    hold = go = close = _refuse


class VirtaxEngine:
    """Every thing it makes carries one run label, so `close` can sweep up whatever is left.

    `at_once` counts every open room, the one being recorded too.
    """

    def __init__(
        self,
        shape: Shape | None = None,
        *,
        at_once: int = 4,
        credentials: tuple[str, str] | None = None,
        client: virtax.AsyncClient | None = None,
        run_id: str | None = None,
        same_name: bool = False,
        keep_clock: bool = False,
    ) -> None:
        """With `same_name` a whole copy is called as its original was. Virtax gives each copy a new name, and
        some software decides by the name: docs/what-a-copy-changes.md.

        With `keep_clock` a whole copy keeps the clock of its point. That needs the patch in virtax-patch/.
        Stock Virtax does not know the label, and sets the clock to the present."""
        self.same_name = same_name
        self.keep_clock = keep_clock
        self.names: dict[str, str] = {}
        self.owns_client = client is None
        try:
            self.client = client or virtax.AsyncClient()
        except virtax.VirtaxError as error:
            raise EngineError(f"{error}. {ADDRESS}") from error
        self.shape = shape or Shape()
        self.credentials = credentials
        self.labels = {"turning-point-run": run_id or uuid.uuid4().hex[:12]}
        self.places = asyncio.Semaphore(at_once)
        self.closing = False
        self._images: dict[str, str] = {}
        self._sign_ins: dict[str, str] = {}
        self._image_lock = asyncio.Lock()

    async def image(self, image: str) -> str:
        """Fetch an image once; every room then starts from its own copy of that disk."""
        async with self._image_lock:
            if image not in self._images:
                kept = await self._signed_in(image) if self.credentials else None
                call = self.client.image.oci(image, credentials=kept, labels=self.labels)
                self._images[image] = (await limited(f"image {image}", call, 600)).disk
            return self._images[image]

    async def _signed_in(self, image: str) -> str:
        """Save the sign-in in the cluster. Only a registry it keeps one for may be at a private address."""
        registry = image.split("/")[0]
        if registry not in self._sign_ins:
            user, password = self.credentials
            call = self.client.registry_credential.create(
                registry, username=user, password=password, labels=self.labels
            )
            self._sign_ins[registry] = (await limited("registry sign-in", call)).id
        return self._sign_ins[registry]

    async def start(self, image: str) -> VirtaxRoom:
        disk = await self.image(image)
        return await self._new(disk, None, self.shape)

    async def open(
        self, moment: Moment, *, keep: Keep = "whole", keep_clock: bool | None = None
    ) -> VirtaxRoom:
        """With `keep_clock` a whole copy goes on from the hour of its point. Left out, the engine decides."""
        point, shape = moment.handle
        boot = next(one.disk for one in point.disks if one.name == "boot")
        room = await self._new(boot, point.id if keep == "whole" else None, shape, point.disks, keep_clock)
        if keep == "whole" and (name := self.names.get(moment.id)):
            # A machine that starts from the disk alone names itself at boot, as the original did.
            try:
                done = await room.run(f"hostname {shlex.quote(name)}", user="root")
                if done.code != 0:
                    raise EngineError(f"the copy could not be called {name!r}: {done}")
            except BaseException:
                await room.close()
                raise
        return room

    async def capture(self, machine: str, label: str) -> tuple[Any, dict[str, float]]:
        client, began = self.client, time.monotonic()
        point = await limited("capture", client.machine.capture(machine, name=label, labels=self.labels))
        taken = time.monotonic()
        point = await limited("point ready", client.point.ready(point))
        if point.failed:
            raise EngineError(f"point {label}: {point.failed}")
        return point, {"capture": taken - began, "ready": time.monotonic() - began}

    async def moment_of(self, machine: str) -> Moment:
        """Save a machine that is not ours. Nothing is run in it, and it is never held, stopped or removed.

        Virtax holds it still for the instant of the capture, a few milliseconds.
        """
        point, seconds = await self.capture(machine, f"of-{machine}")
        if point.inside is None:
            raise EngineError(f"{machine} is not an oci machine")
        nets = tuple(one.name for one in point.shape.devices if isinstance(one, virtax.NetDevice))
        blocks = tuple(
            (one.name, one.mount_at)
            for one in point.shape.devices
            if isinstance(one, virtax.BlockDevice) and one.name != "boot"
        )
        inside = point.inside
        shape = Shape(
            memory=point.shape.memory,
            cpus=point.shape.cpus,
            env=inside.env or None,
            command=inside.command or None,
            args=inside.args or None,
            workdir=inside.workdir,
            user=inside.user,
            stop_signal=inside.stop_signal,
            when_it_ends=inside.when_it_ends,
            env_from=inside.env_from or None,
            files=inside.files or None,
            services=inside.services or None,
            nets=nets,
            blocks=blocks,
        )
        return Moment(point.id, f"of-{machine}", seconds, handle=(point, shape))

    def visit(self, machine: str) -> VirtaxRoom:
        """A machine that is not ours, to run a command in it. It holds no place, and must never be closed."""
        return Visit(self, machine, Shape())

    async def new(
        self,
        disk: str,
        point: str | None,
        shape: Shape,
        *,
        devices: list[Any],
        keep_clock: bool | None = None,
        others: asyncio.Barrier | None = None,
    ) -> VirtaxRoom:
        """A machine with just these devices. Whoever made their networks removes them.

        With `others` it is made only when all that wait there are ready to be made too.
        """
        return await self._new(disk, point, shape, keep_clock=keep_clock, given=devices, others=others)

    async def _new(
        self,
        disk: str,
        point: str | None,
        shape: Shape,
        frozen: Any = (),
        keep_clock: bool | None = None,
        given: list[Any] | None = None,
        others: asyncio.Barrier | None = None,
    ) -> VirtaxRoom:
        if keep_clock is None:
            keep_clock = self.keep_clock
        await self.places.acquire()
        try:
            if self.closing:
                raise EngineError("the engine is closing")
            copied = await self.copied(disk)
            network, devices = (None, given) if given else await self._devices(shape, frozen)
            if others:
                await others.wait()
            if point is not None:
                start = partial(
                    self.client.machine.create,
                    virtax.FromPoint(point=point, disk=copied),
                    devices=devices,
                    labels=self.labels | {"virtax-keep-clock": "true"} if keep_clock else self.labels,
                    wait=True,
                )
            else:
                start = partial(
                    self.client.machine.create,
                    virtax.FromOci(disk=copied),
                    cpus=shape.cpus,
                    memory=shape.memory,
                    env=shape.env,
                    command=shape.command,
                    args=shape.args,
                    workdir=shape.workdir,
                    user=shape.user,
                    stop_signal=shape.stop_signal,
                    when_it_ends=shape.when_it_ends,
                    env_from=shape.env_from,
                    files=shape.files,
                    services=shape.services,
                    devices=devices,
                    labels=self.labels,
                    wait=True,
                )
            return VirtaxRoom(self, arrived("start", await with_room(start)), shape, network)
        except BaseException as error:
            # A machine or disk that was half made carries our label; the final sweep takes it.
            self.places.release()
            if isinstance(error, asyncio.BrokenBarrierError):
                raise EngineError("another machine of the group could not be made") from error
            raise

    async def _devices(self, shape: Shape, frozen: Any) -> tuple[str | None, list[Any] | None]:
        """What a copy needs besides its boot disk: copies of the other disks, and nets that lead nowhere.

        A copy of a real machine may hold half a payment. It must never reach whoever the original talks to.
        """
        disks = {one.name: one.disk for one in frozen}
        devices: list[Any] = [
            virtax.BlockDevice(disk=await self.copied(disks[name]), name=name, mount_at=path)
            for name, path in shape.blocks
        ]
        if not shape.nets:
            return None, devices or None
        network = (await limited("network", self.client.network.create(labels=self.labels))).id
        devices += [virtax.NetDevice(network=network, name=name, egress=False) for name in shape.nets]
        return network, devices

    async def copied(self, disk: str) -> str:
        made = await limited("disk copy", self.client.disk.copy(disk, labels=self.labels, wait=True))
        return usable("disk copy", made).id

    async def drop(self, moment: Moment) -> None:
        try:
            await removed("drop point", lambda: self.client.point.remove(moment.id))
        except EngineError as error:
            log.warning("left for the final sweep: %s", error)

    async def remove_machine(self, machine: str) -> None:
        """Machine first, then each of its disks: `remove(disks="all")` cannot be asked twice."""
        client = self.client
        await removed("stop", lambda: client.machine.stop(machine, force=True, wait=True))
        gone = await removed("remove", lambda: client.machine.remove(machine))
        for disk in gone.left if gone else ():
            await removed("remove disk", lambda disk=disk: client.disk.remove(disk))

    async def remove_network(self, network: str) -> None:
        await removed("remove network", lambda: self.client.network.remove(network))

    async def reach(self, seconds: float = 20) -> None:
        """Ask the server for anything. Without an answer nothing of ours is there, and nothing is swept."""
        try:
            await limited("Virtax", self.client.machine.list(labels=self.labels), seconds)
        except EngineError as error:
            if self.owns_client:
                await self.client.aclose()
            raise EngineError(f"no Virtax server answers ({error}). {ADDRESS}") from error

    async def close(self, seconds: float = 300) -> None:
        """Sweep until nothing with our label is left. Raises EngineError naming what would not go in time."""
        self.closing = True
        left = ["everything"]
        try:
            async with asyncio.timeout(seconds):
                # Only a sweep that finds nothing ends this: a late start can still appear after the first.
                while left:
                    left = await self._sweep()
        except TimeoutError:
            raise EngineError(f"could not remove in {seconds:.0f} s: {', '.join(left)}") from None
        finally:
            if self.owns_client:
                await self.client.aclose()

    async def _sweep(self) -> list[str]:
        """Remove all we can find, in the order they depend on each other. Answers what it found."""
        client = self.client
        kinds: list[tuple[str, Any, Callable[[str], Awaitable[Any]]]] = [
            ("machine", client.machine, self.remove_machine),
            ("point", client.point, lambda one: removed("drop point", lambda: client.point.remove(one))),
            ("network", client.network, self.remove_network),
            ("disk", client.disk, lambda one: removed("remove disk", lambda: client.disk.remove(one))),
            (
                "sign-in",
                client.registry_credential,
                lambda one: removed("remove", lambda: client.registry_credential.remove(one)),
            ),
        ]
        seen = []
        for kind, calls, remove in kinds:
            try:
                found = await limited(f"list {kind}s", calls.list(labels=self.labels))
            except EngineError as error:
                seen.append(str(error))
                continue
            answers = await asyncio.gather(*(remove(one.id) for one in found), return_exceptions=True)
            for one, answer in zip(found, answers, strict=True):
                if isinstance(answer, BaseException) and not isinstance(answer, EngineError):
                    raise answer
                seen.append(f"{kind} {one.id}" + (f" ({answer})" if answer else ""))
        return seen
