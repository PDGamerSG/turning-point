"""More practice on problems that are solved already: the student is led where both kinds of copy agree.

python -m turning_point.guide_job --tables runs/main --model student.gguf --attempts 4 --out runs/guided
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import random
from dataclasses import asdict
from functools import partial
from pathlib import Path

from . import problems
from .agent import Plan, draw_seed
from .engine import Engine, EngineError
from .jobs import CONTEXT, Notes, share
from .model import Model, serve
from .prepare import look_up
from .solve import Table
from .tasks import incident, task
from .teach import agreed, follow

FIRST = 100
"""Guided attempts are numbered from here, so that they are never mixed up with the student's own."""


def solved(folder: Path, families: list[str]) -> list[Path]:
    """The tables of these kinds, in an order that does not depend on what else is in the folder.

    A run may still be solving other kinds. Were they counted, two shards could see different lists.
    """
    paths = [path for path in folder.rglob("*.json") if path.stem.rpartition("-")[0] in families]
    paths.sort(key=lambda path: path.name)
    random.Random(0).shuffle(paths)
    return paths


async def lead(engine: Engine, model: Model, table: Table, given: argparse.Namespace) -> None:
    family, _, seed = table.name.rpartition("-")
    problem = problems.make(family, int(seed))
    one, broken = task(problem, given.image), incident(problem, given.image)

    async def attempt(number: int) -> None:
        dice = random.Random(draw_seed(table.name, "guide", number))
        guide = agreed(partial(look_up, family, int(seed), table), dice)
        try:
            turns, passed = await follow(engine, model, one, broken, Plan(), number, guide)
        except EngineError as error:
            print("no result:", table.name, number, error, flush=True)
            return
        where = {"family": family, "seed": int(seed), "attempt": number, "passed": passed}
        for turn in turns:
            Notes(given.out).add("turns", {**where, **asdict(turn)})
        print(table.name, number, passed, flush=True)

    await asyncio.gather(*(attempt(FIRST + n) for n in range(given.attempts)))


async def main() -> None:
    from .engine.virtax import Shape, VirtaxEngine  # the rest can be tested without Virtax

    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("--tables", type=Path, required=True, help="folder with solved tables, at any depth")
    ask.add_argument("--families", nargs="+", default=list(problems.FAMILIES))
    ask.add_argument("--model", type=Path, required=True)
    ask.add_argument("--image", default=os.environ.get("ROOM_IMAGE"))
    ask.add_argument("--shard", default="0/1")
    ask.add_argument("--attempts", type=int, default=4)
    ask.add_argument("--parallel", type=int, default=4)
    ask.add_argument("--out", type=Path, default=Path("runs/guided"))
    given = ask.parse_args()

    paths = solved(given.tables, given.families)
    print(len(paths), "solved tables", flush=True)
    login = (os.environ["ROOM_USER"], os.environ["ROOM_TOKEN"]) if "ROOM_TOKEN" in os.environ else None
    engine = VirtaxEngine(Shape(memory=384 << 20), at_once=6, credentials=login)
    try:
        async with serve(given.model, parallel=given.parallel, context=CONTEXT) as model:
            for path in share(paths, given.shard):
                await lead(engine, model, Table.from_dict(json.loads(path.read_text())), given)
    finally:
        await engine.close()


if __name__ == "__main__":
    asyncio.run(main())
