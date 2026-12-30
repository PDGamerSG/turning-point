"""Collect practice for every arm on the same problems, and write down what each piece of it cost.

    python -m turning_point.collect --model student.gguf --seeds 0:40 --shard 0/8

choices.jsonl   one saved moment, scored with one kind of copy
attempts.jsonl  one whole attempt from the start, for the `outcome` arm
costs.jsonl     what one problem cost each arm
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import asdict

from . import dataset
from .engine import Engine, EngineError
from .exam import Answer, sit
from .jobs import EXAM_SEEDS, Notes, job, job_options
from .model import Model
from .search import Choice, Plan, Task, draw_seed, explore


async def whole_attempts(
    engine: Engine, model: Model, task: Task, plan: Plan, *, seed: int, budget: int, at_once: int = 4
) -> list[Answer]:
    """Attempt a problem from the start again and again, until as many agent steps are spent as `budget`."""
    done: list[Answer] = []
    tries = 0
    while sum(one.steps for one in done) < budget and tries < budget:
        group = [
            sit(
                engine,
                model,
                task,
                arm="outcome",
                group="practice",
                plan=plan,
                seed=draw_seed(task.name, seed, "outcome", tries + i),
            )
            for i in range(at_once)
        ]
        done += await asyncio.gather(*group)
        tries += at_once
    return done


def measured(choice: Choice, family: str, seed: int) -> dataset.Choice:
    tried = [
        dataset.Tried(
            one.action.text,
            dataset.Count(one.passes, one.copies),
            dataset.Count(one.fresh_passes, one.fresh_copies),
        )
        for one in choice.candidates
    ]
    return dataset.Choice(choice.keep, family, seed, choice.step, choice.talk.messages, tried)


async def practise(
    engine: Engine, model: Model, task: Task, plan: Plan, notes: Notes, *, group: str, seed: int
) -> None:
    """`seed` is the problem's own."""
    began = time.monotonic()
    found = await explore(engine, model, task, plan, seed=seed, keeps=("whole", "files"))
    for choice in found.choices:
        notes.add("choices", asdict(measured(choice, group, seed)))
    tries = await whole_attempts(engine, model, task, plan, seed=seed, budget=found.cost["whole"])
    for one in tries:
        notes.add("attempts", {**vars(one), "group": group, "seed": seed})
    notes.add(
        "costs",
        {
            "task": task.name,
            "group": group,
            "seed": seed,
            "recorded": found.attempt.to_dict(),
            "passed": found.passed,
            "steps": {**found.cost, "outcome": sum(one.steps for one in tries)},
            "no_result": {**found.no_result, "outcome": sum(one.passed is None for one in tries)},
            "seconds": round(time.monotonic() - began, 1),
        },
    )


async def main() -> None:
    ask = job_options(__doc__.splitlines()[0])
    ask.add_argument("--samples", type=int, default=Plan.samples)
    ask.add_argument("--fresh", type=int, default=Plan.fresh)
    ask.add_argument("--moments", type=int, nargs="*", help="steps to try other actions at; default: all")
    ask.add_argument("--follow", type=int, help="steps the model may take in a copy after the tried action")
    given = ask.parse_args()
    if given.seeds.stop > EXAM_SEEDS:
        ask.error(f"seeds from {EXAM_SEEDS} up are kept for the exam")
    plan = Plan(
        samples=given.samples,
        fresh=given.fresh,
        max_steps=given.max_steps,
        moments=tuple(given.moments) if given.moments else None,
        follow=given.follow,
    )

    async with job(given) as (engine, model, tasks, notes, late):
        for one, group, seed in tasks:
            if late():
                print("out of time")
                break
            try:
                await practise(engine, model, one, plan, notes, group=group, seed=seed)
                print("done", one.name, flush=True)
            except EngineError as error:
                notes.add("broken", {"task": one.name, "error": str(error)})
                print("no result", one.name, error, flush=True)


if __name__ == "__main__":
    asyncio.run(main())
