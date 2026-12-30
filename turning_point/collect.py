"""Collect practice for every arm on the same problems, and write down what each piece of it cost.

    python -m turning_point.collect --model student.gguf --image ... --seeds 0:40 --shard 0/8

choices.jsonl   one saved moment, scored with one kind of copy
attempts.jsonl  one whole attempt from the start, for the `outcome` arm
costs.jsonl     what one problem cost each arm
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import time
from collections.abc import Iterator, Sequence
from pathlib import Path

from .engine import Engine, EngineError
from .exam import Answer, sit
from .model import Model, serve
from .search import Plan, Task, explore

log = logging.getLogger(__name__)


async def whole_attempts(
    engine: Engine, model: Model, task: Task, plan: Plan, *, seed: int, budget: int, at_once: int = 4
) -> list[Answer]:
    """Attempt a problem from the start again and again, until as many agent steps are spent as `budget`."""
    done: list[Answer] = []
    tries = 0
    while sum(one.steps for one in done) < budget and tries < budget:
        group = [
            sit(
                engine, model, task, arm="outcome", group="practice", plan=plan, seed=seed + 100 * (tries + i)
            )
            for i in range(at_once)
        ]
        done += await asyncio.gather(*group)
        tries += at_once
    return done


class Notes:
    """Lines are written as soon as they are known, so a stopped job keeps what it has."""

    def __init__(self, folder: Path) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        self.folder = folder

    def add(self, name: str, row: dict) -> None:
        with (self.folder / f"{name}.jsonl").open("a") as file:
            file.write(json.dumps(row) + "\n")


async def practise(
    engine: Engine, model: Model, task: Task, plan: Plan, notes: Notes, *, group: str, seed: int
) -> None:
    began = time.monotonic()
    found = await explore(engine, model, task, plan, seed=seed, keeps=("whole", "files"))
    for choice in found.choices:
        notes.add("choices", {"group": group, **choice.to_dict()})
    tries = await whole_attempts(engine, model, task, plan, seed=seed + 50_000, budget=found.cost["whole"])
    for one in tries:
        notes.add("attempts", {**vars(one), "group": group})
    notes.add(
        "costs",
        {
            "task": task.name,
            "group": group,
            "recorded": found.attempt.to_dict(),
            "passed": found.passed,
            "steps": {**found.cost, "outcome": sum(one.steps for one in tries)},
            "no_result": {**found.no_result, "outcome": sum(one.passed is None for one in tries)},
            "seconds": round(time.monotonic() - began, 1),
        },
    )


def share[T](items: Sequence[T], part: str) -> Iterator[T]:
    """`part` is "i/n": every n-th item, starting with the i-th."""
    which, of = map(int, part.split("/"))
    if not 0 <= which < of:
        raise ValueError(f"no such share: {part}")
    return iter(items[which::of])


def span(text: str) -> range:
    low, high = map(int, text.split(":"))
    return range(low, high)


async def main() -> None:
    from . import problems
    from .engine.virtax import VirtaxEngine
    from .tasks import task

    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("--model", type=Path, required=True)
    ask.add_argument("--image", default=os.environ.get("ROOM_IMAGE"))
    ask.add_argument("--families", nargs="*", default=list(problems.PRACTICE))
    ask.add_argument("--seeds", type=span, default=range(0, 2), help="first:last+1")
    ask.add_argument("--shard", default="0/1")
    ask.add_argument("--minutes", type=float, default=300, help="start no new problem after this long")
    ask.add_argument("--rooms", type=int, default=8)
    ask.add_argument("--parallel", type=int, default=4, help="model answers at the same time")
    ask.add_argument("--samples", type=int, default=Plan.samples)
    ask.add_argument("--fresh", type=int, default=Plan.fresh)
    ask.add_argument("--out", type=Path, default=Path("runs/collect"))
    given = ask.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(message)s")

    plan, notes = Plan(samples=given.samples, fresh=given.fresh), Notes(given.out)
    jobs = list(share([(family, seed) for seed in given.seeds for family in given.families], given.shard))
    login = (os.environ["ROOM_USER"], os.environ["ROOM_TOKEN"]) if "ROOM_TOKEN" in os.environ else None
    engine = VirtaxEngine(at_once=given.rooms, credentials=login)
    end = time.monotonic() + 60 * given.minutes
    try:
        async with serve(given.model, parallel=given.parallel) as model:
            for family, seed in jobs:
                if time.monotonic() > end:
                    print("out of time")
                    break
                one = task(problems.make(family, seed), given.image)
                try:
                    await practise(engine, model, one, plan, notes, group=family, seed=1_000_000 * seed)
                    print("done", one.name, flush=True)
                except EngineError as error:
                    notes.add("broken", {"task": one.name, "error": str(error)})
                    print("no result", one.name, error, flush=True)
    finally:
        await engine.close()


if __name__ == "__main__":
    asyncio.run(main())
