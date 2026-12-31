"""The exam: the same unseen problems for every version of the model, always on whole machines.

python -m turning_point.exam --model student.gguf --adapter whole.gguf --arm whole --seeds 1000:1072
"""

from __future__ import annotations

import asyncio
import logging
import random
import time
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from .agent import RULES, Plan, Task, begin, draw_seed, run_attempt
from .engine import Engine, EngineError
from .model import Model
from .stats import mcnemar, wilson

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Answer:
    """One sitting of one problem. `passed` is None when the machinery failed twice."""

    arm: str
    task: str
    group: str
    passed: bool | None
    steps: int
    talk: list[dict]


async def sit(
    engine: Engine, model: Model, task: Task, *, arm: str, group: str, plan: Plan, seed: int
) -> Answer:
    for _ in range(2):
        try:
            room = await engine.start(task.image)
            try:
                await task.ready(room)
                await task.arm(room)
                done = await run_attempt(
                    room,
                    model,
                    "",
                    start=begin(await task.brief(room), rule=plan.rule),
                    max_steps=plan.max_steps,
                    seed=draw_seed(task.name, seed, "exam"),
                    temperature=plan.temperature,
                )
                passed = (await task.grade(room)).passed
            finally:
                await room.close()
            return Answer(arm, task.name, group, passed, len(done.steps), done.messages)
        except EngineError as error:
            log.warning("no result, once more: %s: %s", task.name, error)
    return Answer(arm, task.name, group, None, 0, [])


async def exam(
    engine: Engine, model: Model, tasks: Sequence[tuple[Task, str]], *, arm: str, plan: Plan, seed: int
) -> list[Answer]:
    """`tasks` are (task, group) pairs. Every arm must get the same tasks and the same seed."""
    sittings = (sit(engine, model, task, arm=arm, group=group, plan=plan, seed=seed) for task, group in tasks)
    return list(await asyncio.gather(*sittings))


def checked(answers: Iterable[Answer]) -> list[Answer]:
    """Refuse an exam that some arms sat only partly, or twice. Missing problems would bias every score."""
    rows = list(answers)
    seen = Counter((one.arm, one.task) for one in rows)
    if twice := [key for key, times in seen.items() if times > 1]:
        raise ValueError(f"sat more than once: {twice[:5]}")
    arms, tasks = {arm for arm, _ in seen}, {task for _, task in seen}
    if missing := [(arm, task) for arm in sorted(arms) for task in sorted(tasks) if (arm, task) not in seen]:
        raise ValueError(f"{len(missing)} sittings are missing, for example {missing[:5]}")
    return rows


@dataclass(frozen=True)
class Score:
    arm: str
    group: str
    passes: int
    runs: int
    low: float
    high: float


def scores(answers: Iterable[Answer]) -> list[Score]:
    """Per arm and group, and per arm over all groups ("all"). Sittings without a result are left out."""
    counts: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])
    for one in answers:
        if one.passed is None:
            continue
        for group in (one.group, "all"):
            counts[one.arm, group][0] += one.passed
            counts[one.arm, group][1] += 1
    return [Score(arm, group, p, n, *wilson(p, n)) for (arm, group), (p, n) in sorted(counts.items())]


@dataclass(frozen=True)
class Comparison:
    """First arm against second, on the problems where both have a result."""

    first: str
    second: str
    problems: int
    only_first: int
    only_second: int
    gain: float
    low: float
    high: float
    chance: float


def compare(answers: Iterable[Answer], first: str, second: str, *, draws: int = 4000) -> Comparison:
    """Exact paired test, and a 95% range for the gain from redrawing whole problems."""
    by_task: dict[str, dict[str, bool]] = defaultdict(dict)
    for one in answers:
        if one.passed is not None:
            by_task[one.task][one.arm] = one.passed
    gaps = [int(row[first]) - int(row[second]) for row in by_task.values() if first in row and second in row]
    if not gaps:
        raise ValueError(f"no problem was sat by both {first} and {second}")
    dice = random.Random(0)
    drawn = sorted(sum(dice.choices(gaps, k=len(gaps))) / len(gaps) for _ in range(draws))
    ahead, behind = gaps.count(1), gaps.count(-1)
    return Comparison(
        first,
        second,
        len(gaps),
        ahead,
        behind,
        sum(gaps) / len(gaps),
        drawn[int(0.025 * draws)],
        drawn[int(0.975 * draws) - 1],
        mcnemar(ahead, behind),
    )


async def main() -> None:
    from .jobs import EXAM_SEEDS, job, job_options

    ask = job_options(__doc__.splitlines()[0])
    ask.add_argument("--arm", required=True, help="name of this version of the model")
    ask.add_argument(
        "--tell", choices=sorted(RULES), help="follow-up: put the lesson into words, in this wording"
    )
    ask.add_argument("--pilot", action="store_true", help="allow practice problems; not an exam")
    ask.add_argument("--temperature", type=float, default=0.2)
    given = ask.parse_args()
    if given.seeds.start < EXAM_SEEDS and not given.pilot:
        ask.error(f"exam problems have seeds from {EXAM_SEEDS} up; use --pilot to try others")
    plan = Plan(
        max_steps=given.max_steps,
        temperature=given.temperature,
        rule="" if given.tell is None else RULES[given.tell],
    )

    async with job(given) as (engine, model, tasks, notes, late):

        async def one(task: Task, group: str, seed: int) -> None:
            async with places:
                if late():
                    print("out of time:", task.name)
                    return
                answer = await sit(engine, model, task, arm=given.arm, group=group, plan=plan, seed=seed)
                notes.add("answers", vars(answer))
                print(answer.passed, answer.steps, answer.task, flush=True)

        places = asyncio.Semaphore(given.parallel)
        began = time.monotonic()
        await asyncio.gather(*(one(*row) for row in tasks))
        print(f"{len(tasks)} problems in {time.monotonic() - began:.0f} s")


if __name__ == "__main__":
    asyncio.run(main())
