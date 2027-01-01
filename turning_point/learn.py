"""Learn which copies behave alike under the commands and the power cut.

The observation tree records the description and the grade at every prefix.
As in L# we keep one access word for each state we can tell apart. A shared
suffix with different observations is evidence that two words are apart.

The W-method test covers every sequence if the machine is deterministic under
these inputs and has at most `extra` more distinguishable states than we found.
Testing cannot establish that bound.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Self

from .engine import Engine, EngineError, Moment, Room
from .engine.base import to_the_end
from .solve import LOOKS, Incident, State, Table, together

CUT = None
Word = tuple[str | None, ...]
Observation = tuple[State, bool]
Points = tuple[Moment, ...]
Witnesses = dict[tuple[int, int], Word]


@dataclass
class Learned:
    table: Table
    witnesses: Witnesses
    access: dict[int, Word]
    certificate: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "table": self.table.to_dict(),
            "witnesses": [
                {"left": i, "right": j, "word": list(word)} for (i, j), word in self.witnesses.items()
            ],
            "access": {str(i): list(word) for i, word in self.access.items()},
            "certificate": self.certificate,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        return cls(
            Table.from_dict(data["table"]),
            {(w["left"], w["right"]): tuple(w["word"]) for w in data["witnesses"]},
            {int(i): tuple(word) for i, word in data["access"].items()},
            data["certificate"],
        )


class _NoAnswer(Exception):
    """An observation or a required test could not be trusted."""


def _way(word: Word, names: dict[str, str] | None = None) -> str:
    def say(move: str | None) -> str:
        return "a power cut" if move is CUT else f"`{(names or {}).get(move, move)}`"

    return ", then ".join(map(say, word)) or "the start"


class _Copies:
    """Own all rooms and points, including ones made just as a task is cancelled."""

    def __init__(
        self, engine: Engine, incident: Incident, rooms: int, max_machines: int, counts: dict[str, Any]
    ) -> None:
        self.engine, self.incident = engine, incident
        self.places = asyncio.Semaphore(rooms)
        self.size = len(getattr(engine, "members", {})) or 1
        self.limit = max_machines
        self.counts = counts
        self.rooms: dict[str, Room] = {}
        self.points: dict[str, Moment] = {}

    async def _open(self, point: Moment | None, cut: bool) -> Room:
        if self.counts["machines"] + self.size > self.limit:
            raise _NoAnswer(f"the machine limit is {self.limit}")
        self.counts["machines"] += self.size
        if point is None:
            begin = self.incident.begin
            room = await (begin(self.engine) if begin else self.engine.start(self.incident.image))
        else:
            room = await self.engine.open(point, keep="files" if cut else "whole")
        self.rooms[room.id] = room
        return room

    async def _close(self, room: Room) -> None:
        await room.close()
        del self.rooms[room.id]

    async def _try[T](
        self, point: Moment | None, work: Callable[[Room], Awaitable[T]], what: str, *, cut: bool = False
    ) -> T:
        async with self.places:
            for attempt in range(3):
                try:
                    room = await to_the_end(self._open(point, cut))
                    try:
                        return await work(room)
                    finally:
                        await to_the_end(self._close(room))
                except (EngineError, TimeoutError) as error:
                    self.counts["failed"] += 1
                    why = f"{what}: {str(error) or type(error).__name__}"
                    logging.warning("%s", why)
                    if attempt == 2:
                        raise _NoAnswer(f"{why} (three attempts)") from error
        raise AssertionError("no attempt made")

    async def _save(self, room: Room) -> Moment:
        point = await room.save(f"{self.incident.name}-learn")
        self.points[point.id] = point
        self.counts["points_kept_at_most"] = max(self.counts["points_kept_at_most"], len(self.points))
        return point

    async def capture(self, word: Word, parent: Moment | None) -> tuple[State, Moment]:
        incident = self.incident
        cut = bool(word) and word[-1] is CUT

        async def move(room: Room) -> tuple[State, Moment]:
            if not word:
                if not incident.begin:
                    await incident.ready(room)
                    await incident.arm(room)
            else:
                self.counts["steps"] += 1
                if cut:
                    await incident.ready(room)
                else:
                    await room.run(word[-1], user=incident.user, timeout=incident.move_seconds)
            # As in Solver, the disk must be current before we can try a power cut.
            state = await incident.state(room)
            for _ in range(LOOKS):
                await room.flush()
                before, state = state, await incident.state(room)
                if before == state:
                    await room.hold()
                    return state, await to_the_end(self._save(room))
            raise EngineError("the state kept changing while files were written out")

        return await self._try(parent, move, f"trying {_way(word)}", cut=cut)

    async def grade(self, word: Word, point: Moment) -> bool:
        async def check(room: Room) -> bool:
            passed = await self.incident.passes(room)
            if not isinstance(passed, bool):
                raise EngineError("`passes` gave no answer")
            return passed

        return await self._try(point, check, f"grading after {_way(word)}")

    async def drop(self, points: Points) -> None:
        async def remove(point: Moment) -> None:
            await self.engine.drop(point)
            del self.points[point.id]

        await together(remove(point) for point in points)

    async def clean(self) -> None:
        for room in list(self.rooms.values()):
            await self._close(room)
        await self.drop(tuple(self.points.values()))
