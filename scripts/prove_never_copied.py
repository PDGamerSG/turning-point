"""Do the verdicts of a solved incident hold on machines that were never captured or copied?

    python scripts/prove_never_copied.py incidents/postgres-queue/live.toml --times 5

For each time and each way a fresh machine is started and armed. Then it is given, once, what a copy of the
disk alone recommends, or once the shortest way out from the solved table. No point is ever taken of it. The
exit code is 1 if any trial fails to finish or ends otherwise than the table says.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path

from turning_point.check import incident, read, shortest
from turning_point.engine import EngineError
from turning_point.play import load
from turning_point.solve import Incident, Table

RESULTS = Path(__file__).parent.parent / "results" / "incidents"


def ways(table: Table) -> dict[str, tuple[list[str], bool]]:
    """What to do from the start, and whether the table says that it ends solved."""
    found = {"the table's way": (shortest(table), True)}
    for number, first in enumerate(table.believed(0) or [], 1):
        # Followed in the copy of the disk until it is solved there, as somebody would who rehearsed in it.
        at, way = table.positions[0].after_cut, [first]
        at = table.positions[at].after[first]
        while table.positions[at].wins_in:
            way.append(table.best(at)[0])
            at = table.positions[at].after[way[-1]]
        here = 0
        for move in way:
            here = table.positions[here].after.get(move, here)
        found[f"the disk copy's way {number}"] = (way, bool(table.positions[here].passes))
    return found


async def play(engine, broken: Incident, way: list[str]) -> tuple[bool, dict]:
    room = await engine.start(broken.image)
    try:
        await broken.ready(room)
        await broken.arm(room)
        for move in way:
            await room.run(move, user=broken.user, timeout=broken.move_seconds)
        state = await broken.state(room)
        return await broken.passes(room), state
    finally:
        await room.close()


async def main() -> int:
    from turning_point.engine.virtax import Shape, VirtaxEngine

    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("file", type=Path)
    ask.add_argument("--image", default=os.environ.get("ROOM_IMAGE"))
    ask.add_argument("--times", type=int, default=5)
    given = ask.parse_args()
    if given.times < 1:
        ask.error("--times must be positive")
    said = read(given.file.read_text())
    broken = incident(said | {"image": given.image or said.get("image")})
    table, names = load(RESULTS / f"{said['name']}.json"), said["names"]
    login = (os.environ["ROOM_USER"], os.environ["ROOM_TOKEN"]) if "ROOM_TOKEN" in os.environ else None
    engine, wrong = VirtaxEngine(Shape(memory=512 << 20), at_once=6, credentials=login), 0
    try:
        for name, (way, solved) in ways(table).items():
            ends = await asyncio.gather(
                *(play(engine, broken, way) for _ in range(given.times)), return_exceptions=True
            )
            print(f"{said['name']}, {name}: {', then '.join(names.get(one, one) for one in way)}")
            done = []
            for trial, one in enumerate(ends, 1):
                if isinstance(one, EngineError):
                    print(f"  trial {trial}: no result: {one}")
                elif isinstance(one, BaseException):
                    raise one
                else:
                    done.append(one)
            as_told = sum(passed is solved for passed, _ in done)
            wrong += given.times - as_told
            print(f"  requested {given.times}, finished {len(done)}")
            expected = "solved" if solved else "not solved"
            print(f"  the table says {expected}: {as_told} of {given.times} machines")
            for state in sorted({json.dumps(state, sort_keys=True) for _, state in done}):
                print(f"  they end as {state}")
    finally:
        await engine.close()
    return 1 if wrong else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
