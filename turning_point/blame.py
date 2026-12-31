"""Whose memory decides?

A files-only copy loses all memory at once, so it cannot say which part of it mattered. Here one saved moment
is opened many times, and in each whole copy some services are killed without a goodbye. Their memory is lost.
Everything else lives on: the other processes, their connections, the kernel, the disk. The service manager
then starts them again, as it would after a crash.

Every such copy is one more position in the table of the solved incident. So for each set of services we know
the best plan without their memory, and we can follow that plan on the real machine to see what it does there.
"""

from __future__ import annotations

import asyncio
import json
import logging
import shlex
from collections.abc import Awaitable, Callable, Iterable, Sequence
from dataclasses import dataclass
from itertools import combinations

from .engine import Engine, EngineError, Room
from .solve import Incident, Solver, Table

log = logging.getLogger(__name__)

Kill = Callable[[Room, Sequence[str]], Awaitable[None]]
Names = tuple[str, ...]
Advice = tuple[Names, ...]
"""Plans that are equally good, each a sequence of commands. An empty plan: nothing is left to do. No plan at
all: there is no way to win."""


def groups(services: Sequence[str]) -> list[Names]:
    """Every set of services that can be lost, small ones first."""
    return [some for size in range(1, len(services) + 1) for some in combinations(services, size)]


@dataclass
class Blame:
    services: Names
    table: Table
    lost: dict[Names, list[int]]
    """The position without the memory of these services. More than one: it did not always end alike."""

    def plans(self, at: int) -> Advice | None:
        """Every shortest way to win from here: the advice of who takes this position for the real one.

        None: the position is open, so nobody knows whether there is one.
        """
        here = self.table.positions[at]
        if here.wins_in is None:
            return () if here.proven_lost else None
        if here.wins_in == 0:
            return ((),)
        ways = [(move, *rest) for move in self.table.best(at) for rest in self.plans(here.after[move])]
        return tuple(sorted(ways))

    @property
    def truth(self) -> Advice | None:
        return self.plans(0)

    @property
    def files(self) -> Advice | None:
        """The advice of files-only copies. None: that copy could not be measured, or was left open."""
        cut = self.table.positions[0].after_cut
        return None if cut is None else self.plans(cut)

    def without(self, some: Iterable[str]) -> Advice | None:
        """The advice when the memory of `some` is lost. None: the copies did not agree."""
        wanted = set(some)
        if not wanted:
            return self.truth
        found = next(places for names, places in self.lost.items() if set(names) == wanted)
        advices = {self.plans(at) for at in found}
        return advices.pop() if len(advices) == 1 else None

    def follow(self, plan: Names) -> str:
        """What a plan does to the real machine."""
        at = 0
        for move in plan:
            here = self.table.positions[at]
            if here.proven_lost:
                return "loses"
            if move not in here.after:
                return "unclear"
            at = here.after[move]
        end = self.table.positions[at]
        if end.passes:
            return "solves"
        return "loses" if end.proven_lost else "stops too early" if end.wins_in else "unclear"

    def effect(self, advice: Advice | None) -> str:
        """What the advice does to the real machine, whichever of its plans is taken."""
        if advice is None:
            return "unclear"
        if not advice:
            return "sees no way"
        ends = {self.follow(plan) for plan in advice}
        if len(ends) == 1:
            return ends.pop()
        return "may solve or not" if "solves" in ends else "unclear" if "unclear" in ends else "never solves"

    def _smallest(self, true: Callable[[Names], bool]) -> list[Names]:
        """The sets for which it holds, without those that contain a smaller one."""
        out: list[Names] = []
        for some in sorted(self.lost, key=len):
            if true(some) and not any(set(one) <= set(some) for one in out):
                out.append(some)
        return out

    def deciding(self) -> list[Names]:
        """The smallest losses after which the best plan no longer solves the real machine."""
        return self._smallest(lambda some: self.effect(self.without(some)) not in ("solves", "unclear"))

    def misleading(self) -> list[Names]:
        """The smallest losses that lead to exactly the advice of a files-only copy, where that is wrong."""
        if self.effect(self.files) in ("solves", "unclear"):
            return []
        return self._smallest(lambda some: self.without(some) == self.files)

    def enough(self) -> list[str]:
        """Services whose memory alone still gives a plan that works, where files-only copies give none."""
        if self.effect(self.files) in ("solves", "unclear"):
            return []
        kept = {one: self.without({*self.services} - {one}) for one in self.services}
        return [one for one, advice in kept.items() if self.effect(advice) == "solves"]

    def carrier(self) -> str | None:
        """The one service whose memory carries the decision: without it the plan is wrong. It is enough."""
        alone = [some[0] for some in self.deciding() if len(some) == 1]
        return alone[0] if len(alone) == 1 and alone[0] in self.enough() else None

    @property
    def steady(self) -> bool:
        return all(len(places) == 1 for places in self.lost.values())

    def to_dict(self) -> dict:
        return {
            "services": self.services,
            "truth": self.truth,
            "files_only": self.files,
            "files_only_effect": self.effect(self.files),
            "carrier": self.carrier(),
            "deciding": self.deciding(),
            "misleading": self.misleading(),
            "enough": self.enough(),
            "lost": [
                {
                    "services": some,
                    "positions": places,
                    "advice": self.without(some),
                    "effect": self.effect(self.without(some)),
                }
                for some, places in self.lost.items()
            ],
            "table": self.table.to_dict(),
        }


class Blamer(Solver):
    """The solver, with one more kind of step from the start: some services lose their memory."""

    def __init__(
        self,
        engine: Engine,
        incident: Incident,
        services: Sequence[str],
        kill: Kill,
        *,
        times: int = 3,
        **more,
    ) -> None:
        super().__init__(engine, incident, **more)
        self.services, self.kill, self.times = tuple(services), kill, times
        self.lost: dict[Names, list[int]] = {}

    async def blame(self, *, audits: int = 0, seed: int = 0) -> Blame:
        table = await self.solve(audits=audits, seed=seed)
        return Blame(self.services, table, self.lost)

    async def _expand(self, at: int) -> list[int]:
        new = await super()._expand(at)
        if at != 0:
            return new
        ways = groups(self.services)
        found = await asyncio.gather(*(self._lose(some) for some in ways for _ in range(self.times)))
        for number, some in enumerate(ways):
            here = found[number * self.times : (number + 1) * self.times]
            self.lost[some] = sorted({to for to, _ in here})
        fresh = sorted({to for to, is_new in found if is_new})
        await asyncio.gather(*(self._judge(one) for one in fresh))
        return new + fresh

    async def _lose(self, some: Names) -> tuple[int, bool]:
        """Such a position counts as reached by a power cut: no command leads there."""
        for left in reversed(range(self.tries)):
            try:
                room = await self.engine.open(self.moments[0])
                self.table.machines += 1
                try:
                    await self.kill(room, some)
                    to, new = await self._arrive(room, depth=1, by_cut=True)
                finally:
                    await room.close()
                if to is None:
                    raise EngineError("the table is full")
                return to, new
            except EngineError as error:
                log.warning("%s: without %s: %s", self.incident.name, "+".join(some), error)
                if not left:
                    raise
        raise AssertionError("unreachable")


# The practice room


async def services_in(room: Room) -> list[str]:
    """Every program here that a power cut would end, the partner's too."""
    listed = await room.run("ls /etc/room/units", user="root")
    if listed.code:
        raise EngineError(f"the room does not tell its services: {listed}")
    return ["postgres", *sorted(name.removesuffix(".json") for name in listed.output.split())]


def kill_command(names: Sequence[str]) -> str:
    """All of them are stopped first, so that none can act on the end of another. Prints how many ended.

    A database that was killed repairs its files when it starts again. Nobody can read them before that.
    """
    finds = "; ".join(
        "pgrep -u postgres || exit 3"
        if name == "postgres"
        else f"pgrep -u app,world -f {shlex.quote(f'opsroom[.][a-z]+ {name}$')} || exit 3"
        for name in names
    )
    back = "until /usr/lib/postgresql/17/bin/pg_isready -q -h /run/postgresql; do sleep 0.1; done; "
    return (
        f"set -e; old=$({finds}); kill -STOP $old; kill -KILL $old; "
        "for one in $old; do while [ -d /proc/$one ]; do sleep 0.02; done; done; "
        f"{back if 'postgres' in names else ''}echo $old | wc -w"
    )


async def kill_services(room: Room, names: Sequence[str]) -> None:
    """End them without a goodbye. The service manager starts them again; `settle` waits for that."""
    done = await room.run(kill_command(names), user="root", timeout=40)
    if done.code or int(done.output) < len(names):
        raise EngineError(f"could not kill {', '.join(names)}: {done}")


def report(found: Sequence[Blame]) -> str:
    """One line for each incident, then one for each loss after which the best plan is wrong."""

    def words(advice: Advice | None) -> str:
        if advice is None:
            return "unclear"
        plans = [", then ".join(f"`{move}`" for move in plan) or "nothing to do" for plan in advice]
        more = f" (or {len(plans) - 1} more)" if len(plans) > 1 else ""
        return (plans[0] if plans else "no way to win") + more

    def sets(some: Sequence[Names]) -> str:
        return ", ".join(" + ".join(one) for one in some) or "none"

    lines = [
        "| Incident | Best plan | Files-only copies say | which really | Memory that decides "
        "| Losing only this misleads as a files-only copy does | Enough by itself |",
        "|---|---|---|---|---|---|---|",
    ]
    for one in found:
        lines.append(
            f"| {one.table.name} | {words(one.truth)} | {words(one.files)} | {one.effect(one.files)} "
            f"| {sets(one.deciding())} | {sets(one.misleading())} | {', '.join(one.enough()) or 'none'} |"
        )
    lines += ["", "| Incident | Memory lost | Best plan then | which really |", "|---|---|---|---|"]
    for one in found:
        for some in one.lost:
            advice = one.without(some)
            if (effect := one.effect(advice)) != "solves":
                lines.append(f"| {one.table.name} | {' + '.join(some)} | {words(advice)} | {effect} |")
    return "\n".join(lines)


def dump(found: Blame) -> str:
    return json.dumps(found.to_dict())
