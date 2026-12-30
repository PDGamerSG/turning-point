"""Solve incidents on Virtax and write down their tables.

python -m turning_point.solve_job --families export_job --seeds 0:2 --out runs/tables
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import time
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from . import problems
from .engine import EngineError
from .engine.virtax import Shape, VirtaxEngine
from .jobs import share, span
from .solve import Solver, Table, findings
from .tasks import incident


def describe(table: Table, seconds: float) -> str:
    kinds = Counter("lost" if one.wins_in is None else "won" for one in table.positions if not one.needs_cut)
    only_cut = sum(one.needs_cut for one in table.positions)
    lines = [
        f"{table.name}: {kinds['won']} won, {kinds['lost']} lost, {only_cut} more after a power cut; "
        f"{'complete' if table.complete else 'NOT complete'}",
        f"  {table.machines} machines in {seconds:.0f} s, {table.merged} merges, audit {table.audit}",
        f"  at the start: best is {table.best(0)}, files-only copies say {table.believed(0)}",
    ]
    return "\n".join(lines)


async def main() -> int:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("--image", default=os.environ.get("ROOM_IMAGE"))
    ask.add_argument("--families", nargs="*", default=list(problems.FAMILIES))
    ask.add_argument("--seeds", type=span, default=range(0, 2), help="first:last+1")
    ask.add_argument("--shard", default="0/1")
    ask.add_argument("--rooms", type=int, default=12)
    ask.add_argument("--audits", type=int, default=6)
    ask.add_argument("--max-positions", type=int, default=400)
    ask.add_argument("--minutes", type=float, default=300)
    ask.add_argument("--out", type=Path, default=Path("runs/tables"))
    given = ask.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(message)s")

    login = (os.environ["ROOM_USER"], os.environ["ROOM_TOKEN"]) if "ROOM_TOKEN" in os.environ else None
    engine = VirtaxEngine(Shape(memory=384 << 20), at_once=given.rooms, credentials=login)
    given.out.mkdir(parents=True, exist_ok=True)
    end, tables = time.monotonic() + 60 * given.minutes, []
    try:
        for seed, family in share([(s, f) for s in given.seeds for f in given.families], given.shard):
            if time.monotonic() > end:
                print("out of time")
                break
            one = incident(problems.make(family, seed), given.image)
            began = time.monotonic()
            try:
                table = await Solver(engine, one, max_positions=given.max_positions).solve(
                    audits=given.audits, seed=seed
                )
            except EngineError as error:
                print("no result:", one.name, error, flush=True)
                continue
            tables.append(table)
            (given.out / f"{one.name}.json").write_text(json.dumps(table.to_dict()))
            print(describe(table, time.monotonic() - began), flush=True)
    finally:
        await engine.close()
    print(json.dumps(asdict(findings(tables))))
    return 0 if tables and all(one.complete and not one.audit.get("different") for one in tables) else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
