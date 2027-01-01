"""Several machines as one room, on a copy of their own network. Nothing is put into them.

Every copy of the group gets a network with an address space of its own. So each machine keeps the address
it had, and so does every connection between them. The originals and other copies have the same addresses at
the same time. That needs the patches in virtax-patch/: stock Virtax keeps such scopes for networks that are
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

from .base import EngineError, Moment, to_the_end
from .group import GroupEngine, GroupRoom, together
from .guard import Guard, guard
from .virtax import Shape, VirtaxRoom, arrived, limited

log = logging.getLogger(__name__)

FIRST, LAST = 0x00F0_0000, 0x00FF_FFFF
"""The numbers of networks that are connected to nothing: virtax-patch/README.md."""

RULES = 16
PATCHED = "38c737a89622ca00"
"""The build that a cluster of 0.1.28 with the patches names. Virtax counts it from its sources
(cluster/build_id.rs), so another patch or another release has another one. The number of the rules does not
tell: since 0.1.29 Virtax has rules 16 of its own."""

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
    """Wait until no connection to one of these sends anything again, and no name is waited for.

    What was on its way at the instant is lost for a copy. TCP sends it again soon. A question for a name is
    asked again only after five seconds, and that long a program can seem to stand still. The resolver of
    glibc shows it as a connected socket. The one of musl does not, and is not waited for.
    Any image has /proc.
    """
    numbers = (int.from_bytes(ipaddress.IPv4Address(one).packed, "little") for one in sorted(addresses))
    ends = "|".join(f"*{number:08X}:*" for number in numbers)
    return f"""n=0
while [ $n -lt 120 ]; do
    busy=
    while read -r _ _ there state _; do
        case "$there" in *:0035) [ "$state" = 01 ] && busy=1 ;; esac
    done <<UDP
$(cat /proc/net/udp /proc/net/udp6 2> /dev/null)
UDP
    while read -r _ _ there state _ _ again _; do
        case "$there" in {ends}) [ "$state" = 01 ] && [ "$again" != 00000000 ] && busy=1 ;; esac
    done <<TCP
$(cat /proc/net/tcp /proc/net/tcp6 2> /dev/null)
TCP
    [ -z "$busy" ] && exit 0
    n=$((n + 1)); sleep 0.1
done
exit 1"""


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


REFUSED = (virtax.Conflict, virtax.Invalid, virtax.Forbidden, virtax.Missing)


async def rests(client: Any, machine: str, phase: str) -> bool:
    """Is it in this phase, and meant to stay there?"""
    now = await limited("machine", client.machine.get(machine), 20)
    return str(now.phase) == str(now.wanted) == phase


async def resumed(client: Any, machine: str) -> str | None:
    """Make a machine go on that we paused. Answers the machine if it could not be done."""
    for attempt in range(12):
        await asyncio.sleep(min(0.5 * attempt, 3))
        try:
            arrived("resume", await limited("resume", client.machine.resume(machine, wait=True), 20))
            return None
        except EngineError as error:
            log.warning("%s does not go on yet: %s", machine, error)
        try:
            if await rests(client, machine, "running"):
                return None
        except EngineError as error:
            log.warning("%s: %s", machine, error)
    return machine


async def require_patch(client: Any) -> None:
    version = await limited("version", client.cluster.version())
    if version.build != PATCHED or version.differing:
        others = f", and other builds on {', '.join(version.differing)}" if version.differing else ""
        raise EngineError(
            f"this cluster runs build {version.build}{others}. That is not the patched Virtax 0.1.28 of "
            f"virtax-patch/ (build {PATCHED}), and only that one knows copied networks"
        )
    if version.rules != RULES:
        raise EngineError(
            f"this cluster applies rules {version.rules}, and copied networks are rules {RULES} of "
            "the patch in virtax-patch/. The cluster has not raised its rules yet"
        )


class ApartEngine(GroupEngine):
    patched = False

    async def rules_known(self) -> None:
        """Does this cluster know copied networks?

        Without the patch, or before the cluster has raised its rules, their numbers are a real fabric's, and
        a copy on it could have a way out.
        """
        if self.patched:
            return
        await require_patch(self.one.client)
        self.patched = True

    async def moment_of(self, machines: Mapping[str, str]) -> Moment:
        """One instant of running machines that are not ours. Nothing is run in them.

        They stand still together until all points are ready. Virtax does not say when a capture has gone
        through, only when it is ready, and a machine that goes on too early would not be of the same instant.
        For small machines that takes some tenths of a second, for big ones that write much it takes longer.
        """
        if machines.keys() != self.members.keys():
            raise EngineError(f"the group has {', '.join(self.members)}, and got {', '.join(machines)}")
        await self.rules_known()  # before anything stands still
        for name, id in machines.items():
            if not await rests(self.one.client, id, "running"):
                raise EngineError(f"{name} is not simply running, or somebody is about to change that")
        ours: list[str] = []
        async with guard() as other:
            try:
                # A pause under way cannot be taken back. So it is waited for, even if we are cancelled.
                await to_the_end(together(self._held(one, ours, other) for one in machines.values()))
                taken = await together(self.one.moment_of(one) for one in machines.values())
                for name, id in machines.items():
                    if not await rests(self.one.client, id, "paused"):
                        raise EngineError(f"{name} was resumed by somebody else before all were captured")
            finally:
                # Whatever happened to us, nobody's machine is left standing.
                await to_the_end(self._all_on(ours, other))
        parts = dict(zip(machines, taken, strict=True))
        return Moment("+".join(one.id for one in taken), "yours", handle=parts)

    async def _held(self, machine: str, ours: list[str], other: Guard) -> None:
        await other.tell("hold", machine)
        try:
            arrival = await limited("pause", self.one.client.machine.pause(machine, wait=True))
        except EngineError as error:
            # If Virtax refused, somebody else may be holding it, and it is not ours to resume.
            if isinstance(error.__cause__, REFUSED):
                await other.tell("free", machine)
            else:
                ours.append(machine)
            raise
        ours.append(machine)
        # Virtax may answer that the pause was called off. Then it runs on, and there is no one instant.
        arrived("pause", arrival)

    async def _all_on(self, machines: Iterable[str], other: Guard) -> None:
        done = await asyncio.gather(*(resumed(self.one.client, machine) for machine in machines))
        still = [machine for machine in done if machine]
        if still:
            raise EngineError(f"STILL PAUSED, resume by hand: {', '.join(still)} (vx machine resume ID)")
        await other.tell("done")

    def visit(self, machines: Mapping[str, str]) -> GroupRoom:
        """The originals, to run a command in them. They must never be closed."""
        return GroupRoom(self, {name: self.one.visit(id) for name, id in machines.items()}, "")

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

            # All at once: each runs for a moment before it is held, and may already ask for another's name.
            others = asyncio.Barrier(len(self.members))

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
                    frozen["boot"], start, shape, devices=devices, keep_clock=keep_clock, others=others
                )
                # It waits for the others. Alone, it would take them for dead.
                await rooms[name].hold()

            async def one_of_all(name: str) -> None:
                try:
                    await one(name)
                except BaseException as error:
                    log.warning("%s of a copy was not made: %s", name, error)
                    await others.abort()  # nobody waits for a machine that will not come
                    raise

            await together(one_of_all(name) for name in self.members)
            room = ApartRoom(self, {name: rooms[name] for name in self.members}, list(made.values()))
            await room.go()
            every = {address for addresses in groups.values() for address in addresses}
            quiet = await together(rooms[name].run(caught_up(every), user="root") for name in sorted(kept))
            for name, done in zip(sorted(kept), quiet, strict=True):
                if done.code:
                    # It can be so in the original too: somebody who sends and is not answered.
                    log.warning("%s still sends or asks something again after 12 s in a copy", name)
            for name in kept:
                if own := self.one.names.get(points[name].id):
                    done = await rooms[name].run(f"hostname {shlex.quote(own)}", user="root")
                    if done.code:
                        raise EngineError(f"the copy could not be called {own!r}: {done}")
            return room
        except BaseException:
            await self._undone(rooms, list(made.values()))
            raise

    async def _apart(self, addresses: str) -> str:
        """A new network that is connected to nothing, and whose addresses are its own."""
        await self.rules_known()
        for _ in range(8):
            scope = virtax.Evpn(vni=random.randint(FIRST, LAST), import_=NOWHERE, export=NOWHERE)
            call = self.one.client.network.create(range=addresses, extern=scope, labels=self.one.labels)
            try:
                return (await limited("copied network", call)).id
            except EngineError as error:
                if not isinstance(error.__cause__, virtax.Conflict):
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
