"""Solve incidents on Virtax and write down their tables.

python -m turning_point.solve_job --families export_job --seeds 0:2 --out runs/tables

With --model, the student also makes some attempts at each problem, and every position it visits is noted.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import time
from collections import Counter
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path

from . import problems
from .agent import Plan
from .engine import EngineError
from .engine.virtax import Shape, VirtaxEngine
from .jobs import CONTEXT, Notes, share, span
from .model import Model, serve
from .play import trusted
from .solve import Solver, Table, findings
from .tasks import incident, task
from .teach import follow


def describe(table: Table, seconds: float) -> str:
    kinds = Counter(
        "won" if one.wins_in is not None else "lost" if one.proven_lost else "open"
        for one in table.positions
        if not one.needs_cut
    )
    only_cut = sum(one.needs_cut for one in table.positions)
    lines = [
        f"{table.name}: {kinds['won']} won, {kinds['lost']} proven lost, {kinds['open']} open, "
        f"{only_cut} more after a power cut; "
        f"{'complete' if table.complete else 'NOT COMPLETE'}",
        f"  {table.machines} machines in {seconds:.0f} s, {table.merged} merges, audit {table.audit}",
        f"  at the start: best is {table.best(0)}, files-only copies say {table.believed(0)}",
    ]
    return "\n".join(lines)


@asynccontextmanager
async def student(path: Path | None, parallel: int) -> AsyncIterator[Model | None]:
    if path is None:
        yield None
        return
    async with serve(path, parallel=parallel, context=CONTEXT) as model:
        yield model


async def attempts(engine: VirtaxEngine, model: Model, problem, given: argparse.Namespace) -> None:
    """The student tries the problem a few times. We note which position it was in before each step."""
    one, broken = task(problem, given.image), incident(problem, given.image)
    plan, notes = Plan(temperature=given.temperature), Notes(given.out)
    done = await asyncio.gather(
        *(follow(engine, model, one, broken, plan, seed) for seed in range(given.attempts)),
        return_exceptions=True,
    )
    for number, made in enumerate(done):
        if isinstance(made, EngineError):
            print("no result:", one.name, "attempt", number, made, flush=True)
        elif isinstance(made, BaseException):
            raise made
        else:
            turns, passed = made
            where = {"family": problem.family, "seed": problem.seed, "attempt": number, "passed": passed}
            for turn in turns:
                notes.add("turns", {**where, **asdict(turn)})
    print(one.name, "attempts:", [made[1] for made in done if isinstance(made, tuple)], flush=True)


async def main() -> int:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("--image", default=os.environ.get("ROOM_IMAGE"))
    ask.add_argument("--families", nargs="*", default=list(problems.FAMILIES))
    ask.add_argument("--seeds", type=span, default=range(0, 2), help="first:last+1")
    ask.add_argument("--shard", default="0/1")
    ask.add_argument("--rooms", type=int, default=12)
    ask.add_argument("--audits", type=int, default=6)
    ask.add_argument("--max-positions", type=int, default=400)
    ask.add_argument("--model", type=Path, help="GGUF file of the student")
    ask.add_argument("--attempts", type=int, default=6)
    ask.add_argument("--parallel", type=int, default=4, help="model answers at the same time")
    ask.add_argument("--temperature", type=float, default=0.8)
    ask.add_argument("--minutes", type=float, default=300)
    ask.add_argument("--out", type=Path, default=Path("runs/tables"))
    given = ask.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(message)s")

    login = (os.environ["ROOM_USER"], os.environ["ROOM_TOKEN"]) if "ROOM_TOKEN" in os.environ else None
    engine = VirtaxEngine(Shape(memory=384 << 20), at_once=given.rooms, credentials=login)
    given.out.mkdir(parents=True, exist_ok=True)
    end, tables, missing = time.monotonic() + 60 * given.minutes, [], 0
    try:
        async with student(given.model, given.parallel) as model:
            for seed, family in share([(s, f) for s in given.seeds for f in given.families], given.shard):
                if time.monotonic() > end:
                    print("out of time")
                    missing += 1
                    break
                problem = problems.make(family, seed)
                one, began = incident(problem, given.image), time.monotonic()
                try:
                    solver = Solver(engine, one, max_positions=given.max_positions)
                    table = await solver.solve(audits=given.audits, seed=seed)
                except EngineError as error:
                    print("no result:", one.name, error, flush=True)
                    missing += 1
                    continue
                tables.append(table)
                (given.out / f"{one.name}.json").write_text(json.dumps(table.to_dict()))
                print(describe(table, time.monotonic() - began), flush=True)
                if model:
                    await attempts(engine, model, problem, given)
    finally:
        await engine.close()
    print(json.dumps(asdict(findings(tables))))
    return 0 if tables and not missing and all(one.complete and trusted(one) for one in tables) else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
