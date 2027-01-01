"""Several machines as one room: captured at one instant, and copied with the connections between them open.

A copy of a machine gets a new address, and two Virtax networks cannot have the same one. So the machines of
a group talk over a network of their own inside the guests (VXLAN), with addresses that never change. The
device, its addresses and every connection over it are part of the memory of a point. In a copy only one thing
is set anew: at which outer address each of the others is now.

A command names its machine, as in "standby: pg_ctl promote". Without a name it is run on all of them.
"""

from __future__ import annotations

import asyncio
import logging
import shlex
from collections.abc import Awaitable, Collection, Iterable, Mapping
from dataclasses import replace
from typing import Any

import virtax

from .base import NO_ANSWER, EngineError, Keep, Moment, Result
from .virtax import Shape, VirtaxEngine, VirtaxRoom, limited

log = logging.getLogger(__name__)

DEVICE, PORT = "tp0", 4789
SPACE = 1450 - 50
"""What is left of a packet on a Virtax network after the outer headers."""


async def together[T](calls: Iterable[Awaitable[T]]) -> list[T]:
    """All of them, to the end. The first failure is raised when none is running any more."""
    done = await asyncio.gather(*calls, return_exceptions=True)
    for one in done:
        if isinstance(one, BaseException):
            raise one
    return done


def inner(number: int) -> tuple[str, str]:
    """The address and the hardware address of a machine in its group. They are the same in every copy."""
    return f"10.77.0.{number}", f"02:54:50:00:00:{number:02x}"


def joining(me: str, outer: Mapping[str, str]) -> str:
    """The script that joins one machine to the others. It may be run again at any time.

    `outer` holds the address that each machine has on the Virtax network now, in the order of the group.
    """
    numbers = {name: number for number, name in enumerate(outer, 1)}
    address, hardware = inner(numbers[me])
    lines = [
        "set -e",
        f"ip link show {DEVICE} > /dev/null 2>&1 ||"
        f" ip link add {DEVICE} address {hardware} mtu {SPACE} type vxlan id 77 dstport {PORT} nolearning",
        f"ip address replace {address}/24 dev {DEVICE}",
        f"ip link set {DEVICE} up",
    ]
    for name, number in numbers.items():
        there, card = inner(number)
        # Whole lines only, and /etc/hosts cannot be replaced in every guest, so it is appended to.
        line = shlex.quote(f"{there} {name}")
        lines.append(f"grep -qxF {line} /etc/hosts || echo {line} >> /etc/hosts")
        if name != me:
            lines.append(f"ip neigh replace {there} lladdr {card} dev {DEVICE} nud permanent")
            lines.append(f"bridge fdb replace {card} dev {DEVICE} dst {outer[name]}")
    return "\n".join(lines)


CAUGHT_UP = f"""for _ in $(seq 100); do
    ss -Htno dst {inner(0)[0]}/24 | grep -Eq 'timer:\\(on,[^,]*,[1-9]' || exit 0
    sleep 0.1
done"""
"""Wait until no connection to the others is sending anything again. What was sent while a copy was not yet
joined is lost, and TCP waits longer after every try. That silence could be taken for a machine at rest."""


def addressed(command: str, names: Collection[str]) -> tuple[str | None, str]:
    """Which machine is meant, and what it is to do."""
    name, colon, rest = command.partition(":")
    return (name, rest.strip()) if colon and name in names else (None, command)


class GroupRoom:
    """The machines of a group, as one room."""

    def __init__(self, engine: GroupEngine, rooms: Mapping[str, VirtaxRoom], network: str) -> None:
        self.engine, self.rooms, self.network = engine, dict(rooms), network
        self.id = "+".join(one.id for one in self.rooms.values())
        self.closed = False

    async def run(self, command: str, *, user: str = "ops", timeout: float = 20) -> Result:
        name, rest = addressed(command, self.rooms)
        if name:
            return await self.rooms[name].run(rest, user=user, timeout=timeout)
        done = await together(one.run(rest, user=user, timeout=timeout) for one in self.rooms.values())
        told = [f"[{name}] {one.output}" for name, one in zip(self.rooms, done, strict=True) if one.output]
        # A failed check on one member cannot answer for a missing check on another.
        code = next((one.code for one in done if one.code in NO_ANSWER), None)
        if code is None:
            code = next((one.code for one in done if one.code), 0)
        return Result(code, "\n".join(told))

    async def flush(self) -> None:
        await together(one.flush() for one in self.rooms.values())

    async def hold(self) -> None:
        await together(one.hold() for one in self.rooms.values())

    async def go(self) -> None:
        await together(one.go() for one in self.rooms.values())

    async def save(self, label: str) -> Moment:
        """One instant of all. The room must be held.

        No machine is captured before every one of them stands still. So whatever one has received, the other
        has sent. A packet that was on its way is lost, as on any network, and TCP sends it again.
        """
        saved = await asyncio.gather(
            *(one.save(f"{label}-{name}") for name, one in self.rooms.items()), return_exceptions=True
        )
        parts = {name: one for name, one in zip(self.rooms, saved, strict=True) if isinstance(one, Moment)}
        moment = Moment(
            "+".join(one.id for one in parts.values()),
            label,
            {"ready": max((one.seconds["ready"] for one in parts.values()), default=0.0)},
            handle=parts,
        )
        for one in saved:
            if isinstance(one, BaseException):
                await self.engine.drop(moment)
                raise one
        return moment

    async def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        try:
            await self.engine.taken_down(self.rooms.values(), self.network)
        finally:
            self.engine.places.release()


class GroupEngine:
    """Rooms of several machines, made with the engine for one. `members` gives each its environment."""

    def __init__(self, one: VirtaxEngine, members: Mapping[str, Mapping[str, str]], *, at_once: int) -> None:
        """`at_once` counts machines, as in the engine for one."""
        if at_once < len(members):
            raise EngineError(f"{len(members)} machines do not fit into {at_once} places")
        self.one, self.members = one, dict(members)
        # A group that waits for its last place while another does the same would wait for ever.
        self.places = asyncio.Semaphore(at_once // len(self.members))

    def shape(self, name: str) -> Shape:
        own = self.one.shape
        return replace(own, env={**(own.env or {}), **self.members[name]})

    async def start(self, image: str) -> GroupRoom:
        disk = await self.one.image(image)
        return await self._new({name: (disk, None, self.shape(name)) for name in self.members})

    def kept(self, keep: Keep | Collection[str]) -> set[str]:
        """The machines that keep their memory."""
        names = {"whole": set(self.members), "files": set()}[keep] if isinstance(keep, str) else set(keep)
        if unknown := names - self.members.keys():
            raise EngineError(f"no machine of the group is called {', '.join(sorted(unknown))}")
        return names

    async def open(
        self, moment: Moment, *, keep: Keep | Collection[str] = "whole", keep_clock: bool | None = None
    ) -> GroupRoom:
        """A copy of all of them. `keep` can also name the machines that keep their memory: the others start
        again from the disk of the same instant. `keep_clock` is as in the engine for one."""
        kept, plan = self.kept(keep), {}
        for name, part in moment.handle.items():
            point, shape = part.handle
            boot = next(one.disk for one in point.disks if one.name == "boot")
            plan[name] = (boot, point.id if name in kept else None, shape)
        return await self._new(plan, keep_clock)

    async def _new(
        self, plan: Mapping[str, tuple[str, str | None, Shape]], keep_clock: bool | None = None
    ) -> GroupRoom:
        await self.places.acquire()
        rooms: dict[str, VirtaxRoom] = {}
        network = ""
        try:
            made = await limited("network", self.one.client.network.create(labels=self.one.labels))
            network = made.id

            async def one(name: str) -> None:
                disk, point, shape = plan[name]
                net = virtax.NetDevice(network=network, egress=False)
                rooms[name] = await self.one.new(disk, point, shape, devices=[net], keep_clock=keep_clock)
                # It waits for the others. Alone, it would take them for dead.
                await rooms[name].hold()

            await together(one(name) for name in plan)
            # In the order of the group, which decides the inner addresses.
            room = GroupRoom(self, {name: rooms[name] for name in self.members}, network)
            await self._join(room)
            for name, one_room in room.rooms.items():
                if own := self.one.names.get(plan[name][1]):
                    done = await one_room.run(f"hostname {shlex.quote(own)}", user="root")
                    if done.code:
                        raise EngineError(f"{name} could not be called {own!r}: {done}")
            return room
        except BaseException:
            try:
                await self.taken_down(rooms.values(), network)
            finally:
                self.places.release()
            raise

    async def _join(self, room: GroupRoom) -> None:
        placed = await together(
            limited("machine", self.one.client.machine.get(one.id)) for one in room.rooms.values()
        )
        outer = {name: address_of(one) for name, one in zip(room.rooms, placed, strict=True)}
        await room.go()
        done = await together(one.run(joining(name, outer), user="root") for name, one in room.rooms.items())
        for name, one in zip(room.rooms, done, strict=True):
            if one.code:
                raise EngineError(f"{name} could not be joined to the others: {one.output}")
        await together(one.run(CAUGHT_UP, user="root") for one in room.rooms.values())

    async def taken_down(self, rooms: Iterable[VirtaxRoom], network: str) -> None:
        await asyncio.gather(*(one.close() for one in rooms))
        if network:
            try:
                await self.one.remove_network(network)
            except EngineError as error:
                log.warning("left for the final sweep: %s", error)

    async def drop(self, moment: Moment) -> None:
        await asyncio.gather(*(self.one.drop(one) for one in moment.handle.values()))

    async def close(self) -> None:
        await self.one.close()


def address_of(placed: Any) -> str:
    for device in placed.shape.devices:
        if isinstance(device, virtax.NetDevice) and device.address:
            return str(device.address)
    raise EngineError(f"{placed.id} has no address on the network of its group")
