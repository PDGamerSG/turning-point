"""Whose memory carries the decision? For each incident, kill services in whole copies and solve what is left.

No language model takes part. See turning_point/blame.py.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
import time
from pathlib import Path

from turning_point import problems
from turning_point.blame import Blame, Blamer, dump, kill_services, report, services_in
from turning_point.engine import Engine, EngineError
from turning_point.engine.virtax import Shape, VirtaxEngine
from turning_point.jobs import share, span
from turning_point.solve_job import describe
from turning_point.tasks import incident


async def one(engine: Engine, family: str, seed: int, given: argparse.Namespace) -> Blame:
    problem = problems.make(family, seed)
    broken = incident(problem, given.image)
    room = await engine.start(given.image)
    try:
        await problems.arm(room, problem)
        services = await services_in(room)
    finally:
        await room.close()
    solver = Blamer(engine, broken, services, kill_services, times=given.times)
    return await solver.blame(audits=given.audits, seed=seed)


async def main() -> int:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("--image", default=os.environ.get("ROOM_IMAGE"), required="ROOM_IMAGE" not in os.environ)
    ask.add_argument("--families", nargs="*", default=list(problems.FAMILIES))
    ask.add_argument("--seeds", type=span, default=range(0, 4), help="first:last+1")
    ask.add_argument("--shard", default="0/1")
    ask.add_argument("--rooms", type=int, default=12)
    ask.add_argument("--times", type=int, default=3, help="copies for each set of services")
    ask.add_argument("--audits", type=int, default=6)
    ask.add_argument("--out", type=Path, default=Path("runs/blame"))
    given = ask.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(message)s")

    login = (os.environ["ROOM_USER"], os.environ["ROOM_TOKEN"]) if "ROOM_TOKEN" in os.environ else None
    engine = VirtaxEngine(Shape(memory=384 << 20), at_once=given.rooms, credentials=login)
    given.out.mkdir(parents=True, exist_ok=True)
    found: list[Blame] = []
    failed = 0
    try:
        for family, seed in share([(f, s) for f in given.families for s in given.seeds], given.shard):
            began = time.monotonic()
            try:
                blamed = await one(engine, family, seed, given)
            except EngineError as error:
                print("no result:", family, seed, error, flush=True)
                failed += 1
                continue
            found.append(blamed)
            (given.out / f"{blamed.table.name}.json").write_text(dump(blamed))
            print(describe(blamed.table, time.monotonic() - began), flush=True)
            print("  the memory that carries it:", blamed.carrier() or blamed.deciding(), flush=True)
    finally:
        await engine.close()
    print(report(found))
    good = [
        one.steady and not (one.table.audit.get("different") or one.table.audit.get("repaired"))
        for one in found
    ]
    return 0 if good and all(good) and not failed else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
