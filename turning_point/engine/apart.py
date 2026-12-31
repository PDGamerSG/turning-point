"""Several machines as one room, on a copy of their own network. Nothing is put into them.

Every copy of the group gets a network with an address space of its own. So each machine keeps the address
it had, and so does every connection between them, while the originals and other copies have the same
addresses at the same time. That needs the patch in virtax-patch/: stock Virtax keeps such scopes for networks that are
connected to a fabric, and refuses one that is connected to nothing.
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import random
import shlex
from collections.abc import Iterable, Mapping
from typing import Any

import virtax

from .base import EngineError, Moment
from .group import GroupEngine, GroupRoom, together
from .virtax import Shape, VirtaxRoom, limited

log = logging.getLogger(__name__)

FIRST, LAST = 0x00F0_0000, 0x00FF_FFFF
"""The numbers of networks that are connected to nothing: virtax-patch/README.md."""

NOWHERE = ["65535:0"]
"""Virtax wants a route target for every network with a scope. Of these it tells nobody."""


def block(addresses: Iterable[str]) -> str:
    """The smallest range that holds them, none of them as its first two addresses or its last."""
    given = [ipaddress.IPv4Address(one) for one in addresses]
    for prefix in range(29, 0, -1):
        found = ipaddress.ip_network((given[0], prefix), strict=False)
        inside = (one in found and found[1] < one < found[-1] for one in given)
        if all(inside):
            return str(found)
    raise EngineError(f"no range holds {', '.join(map(str, given))}")


def caught_up(addresses: Iterable[str]) -> str:
    """Wait until no connection to one of these sends anything again. Any image has /proc."""
    numbers = (int.from_bytes(ipaddress.IPv4Address(one).packed, "little") for one in sorted(addresses))
    ends = "|".join(f"*{number:08X}:*" for number in numbers)
    return f"""n=0
while [ $n -lt 100 ]; do
    busy=
    while read -r _ _ there state _ _ again _; do
        case "$there" in {ends}) [ "$state" = 01 ] && [ "$again" != 00000000 ] && busy=1 ;; esac
    done <<TCP
$(cat /proc/net/tcp /proc/net/tcp6 2> /dev/null)
TCP
    [ -z "$busy" ] && break
    n=$((n + 1)); sleep 0.1
done"""


def nets(devices: Iterable[Any]) -> list[virtax.NetDevice]:
    return [one for one in devices if isinstance(one, virtax.NetDevice)]


class ApartRoom(GroupRoom):
    """A copy can have several networks: one for each that its machines were on."""

    def __init__(self, engine: ApartEngine, rooms: Mapping[str, VirtaxRoom], networks: list[str]) -> None:
        super().__init__(engine, rooms, "")
        self.networks = networks

    async def close(self) -> None:
        try:
            await super().close()
        finally:
            await self.engine.forget(self.networks)
            self.networks = []


class ApartEngine(GroupEngine):
    async def moment_of(self, machines: Mapping[str, str]) -> Moment:
        """One instant of running machines that are not ours. Nothing is run in them.

        They stand still together, for as long as it takes to capture them all: some tenths of a second.
        """
        if machines.keys() != self.members.keys():
            raise EngineError(f"the group has {', '.join(self.members)}, and got {', '.join(machines)}")
        client = self.one.client
        for name, id in machines.items():
            phase = str((await limited("machine", client.machine.get(id))).phase)
            if phase != "running":
                raise EngineError(f"{name} is {phase}, not running")
        try:
            await together(
                limited("pause", client.machine.pause(one, wait=True)) for one in machines.values()
            )
            taken = await together(self.one.moment_of(one) for one in machines.values())
        finally:
            # Whatever happened to us, nobody's machine is left standing.
            await asyncio.shield(self._on(machines.values()))
        parts = dict(zip(machines, taken, strict=True))
        return Moment("+".join(one.id for one in taken), "yours", handle=parts)

    def visit(self, machines: Mapping[str, str]) -> GroupRoom:
        """The originals, to run a command in them. They must never be closed."""
        return GroupRoom(self, {name: self.one.visit(id) for name, id in machines.items()}, "")

    async def _on(self, machines: Iterable[str]) -> None:
        calls = [limited("resume", self.one.client.machine.resume(one, wait=True)) for one in machines]
        for one in await asyncio.gather(*calls, return_exceptions=True):
            if isinstance(one, BaseException):
                log.error("a machine may still stand still: %s", one)

    async def _new(
        self, plan: Mapping[str, tuple[str, str | None, Shape]], keep_clock: bool | None = None
    ) -> GroupRoom:
        raise NotImplementedError("a room of this engine is made by `start` or `open`")

    async def start(self, image: str) -> GroupRoom:
        """The original: on an ordinary network, where each machine is found by its name in the group."""
        disk = await self.one.image(image)
        await self.places.acquire()
        made: list[str] = []
        rooms: dict[str, VirtaxRoom] = {}
        try:
            made.append((await limited("network", self.one.client.network.create(labels=self.one.labels))).id)

            async def one(name: str) -> None:
                net = virtax.NetDevice(network=made[0], names=(name,), egress=False)
                rooms[name] = await self.one.new(disk, None, self.shape(name), devices=[net])

            await together(one(name) for name in self.members)
            return ApartRoom(self, {name: rooms[name] for name in self.members}, made)
        except BaseException:
            await self._undone(rooms, made)
            raise

    async def open(self, moment, *, keep="whole", keep_clock=None) -> GroupRoom:
        kept = self.kept(keep)
        await self.places.acquire()
        made: dict[str, str] = {}
        rooms: dict[str, VirtaxRoom] = {}
        try:
            points = {name: part.handle[0] for name, part in moment.handle.items()}
            groups: dict[str, list[str]] = {}
            for point in points.values():
                for net in nets(point.shape.devices):
                    groups.setdefault(str(net.network), []).append(str(net.address))
            for network, addresses in groups.items():
                made[network] = await self._apart(block(addresses))

            async def one(name: str) -> None:
                point, shape = moment.handle[name].handle
                frozen = {one.name: one.disk for one in point.disks}
                devices: list[Any] = [
                    virtax.BlockDevice(disk=await self.one.copied(frozen[disk]), name=disk, mount_at=path)
                    for disk, path in shape.blocks
                ]
                devices += [
                    virtax.NetDevice(
                        network=made[str(net.network)],
                        name=net.name,
                        address=net.address,
                        names=net.names,
                        egress=False,
                    )
                    for net in nets(point.shape.devices)
                ]
                start = point.id if name in kept else None
                rooms[name] = await self.one.new(
                    frozen["boot"], start, shape, devices=devices, keep_clock=keep_clock
                )
                # It waits for the others. Alone, it would take them for dead.
                await rooms[name].hold()

            await together(one(name) for name in self.members)
            room = ApartRoom(self, {name: rooms[name] for name in self.members}, list(made.values()))
            await room.go()
            every = {address for addresses in groups.values() for address in addresses}
            await together(rooms[name].run(caught_up(every), user="root") for name in kept)
            for name in kept:
                if own := self.one.names.get(points[name].id):
                    await rooms[name].run(f"hostname {shlex.quote(own)}", user="root")
            return room
        except BaseException:
            await self._undone(rooms, list(made.values()))
            raise

    async def _apart(self, addresses: str) -> str:
        """A new network that is connected to nothing, and whose addresses are its own."""
        for _ in range(8):
            scope = virtax.Evpn(vni=random.randint(FIRST, LAST), import_=NOWHERE, export=NOWHERE)
            call = self.one.client.network.create(range=addresses, extern=scope, labels=self.one.labels)
            try:
                return (await limited("copied network", call)).id
            except EngineError as error:
                if not isinstance(error.__cause__, virtax.Conflict):
                    if "InOwnAddresses" in str(getattr(error.__cause__, "failure", "")):
                        raise EngineError(
                            f"this Virtax does not have the patch in virtax-patch/ ({error})"
                        ) from error
                    raise
                log.info("the number %d is taken, another one is tried", scope.vni)
        raise EngineError("no free number for a copied network was found in 8 tries")

    async def _undone(self, rooms: Mapping[str, VirtaxRoom], networks: list[str]) -> None:
        try:
            await asyncio.gather(*(one.close() for one in rooms.values()))
            await self.forget(networks)
        finally:
            self.places.release()

    async def forget(self, networks: Iterable[str]) -> None:
        for network in networks:
            try:
                await self.one.remove_network(network)
            except EngineError as error:
                log.warning("left for the final sweep: %s", error)
