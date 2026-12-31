"""Positions that the solver left open: does the way out that we worked out on paper win on a real machine?

    python scripts/prove_open.py results/tables/held_lock-0.json results/tables/held_lock-1.json --times 3

Each time a fresh machine is started and armed. It is never captured. It gets the commands that lead to the
open position, and the state it is then in must be the one in the table. Then it gets the way from paper, and is
graded.
The exit code is 1 if anything ends otherwise.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from collections import deque
from pathlib import Path

from turning_point.engine.virtax import Shape, VirtaxEngine
from turning_point.paper import paper, way_out
from turning_point.problems import make
from turning_point.solve import Incident, Table
from turning_point.tasks import incident


def way_to(table: Table, wanted: int) -> list[str]:
    """The fewest commands from the start to a position."""
    ways, line = {0: []}, deque([0])
    while wanted not in ways:
        here = line.popleft()
        for move, there in table.positions[here].after.items():
            if there not in ways:
                ways[there] = [*ways[here], move]
                line.append(there)
    return ways[wanted]


async def play(engine: VirtaxEngine, broken: Incident, first: list[str], state: dict, then: list[str]) -> str:
    room = await engine.start(broken.image)
    try:
        await broken.ready(room)
        await broken.arm(room)
        for number, move in enumerate([*first, *then], 1):
            await room.run(move, user=broken.user, timeout=broken.move_seconds)
            seen = await broken.state(room)
            if number == len(first) and seen != state:
                return f"another state than in the table: {json.dumps(seen)}"
        return "solved" if await broken.passes(room) else "not solved"
    finally:
        await room.close()


async def main() -> int:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("tables", type=Path, nargs="+")
    ask.add_argument("--times", type=int, default=3)
    ask.add_argument("--rooms", type=int, default=6)
    given = ask.parse_args()
    login = (os.environ["ROOM_USER"], os.environ["ROOM_TOKEN"])
    engine = VirtaxEngine(Shape(memory=384 << 20), at_once=given.rooms, credentials=login)
    wrong = 0

    async def one(path: Path, table: Table, at: int) -> None:
        nonlocal wrong
        family, seed = table.name.rsplit("-", 1)
        problem, here = make(family, int(seed)), table.positions[at]
        then = way_out(paper(problem), here.state, table.moves) or []
        broken, first = incident(problem, os.environ["ROOM_IMAGE"]), way_to(table, at)
        ends = await asyncio.gather(
            *(play(engine, broken, first, here.state, then) for _ in range(given.times))
        )
        wrong += sum(end != "solved" for end in ends)
        print(
            f"{path.name}, position {at}: {'; '.join(first)}\n  then: {'; '.join(then)}\n  {', '.join(ends)}"
        )

    try:
        jobs = []
        for path in given.tables:
            table = Table.from_dict(json.loads(path.read_text()))
            for position in table.positions:
                if position.open_because and position.wins_in is None and not position.needs_cut:
                    jobs.append(one(path, table, position.id))
        await asyncio.gather(*jobs)
    finally:
        await engine.close()
    return int(bool(wrong) or not jobs)


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
