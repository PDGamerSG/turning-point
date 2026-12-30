"""Join the practice problems to the search and the exam, which know nothing about them."""

from __future__ import annotations

from functools import partial

from . import problems
from .problems import Problem
from .search import Task


def task(problem: Problem, image: str) -> Task:
    async def arm(room, problem=problem):
        await problems.arm(room, problem)

    return Task(
        name=f"{problem.family}-{problem.seed}",
        prompt=problem.prompt,
        image=image,
        arm=arm,
        ready=problems.wait_ready,
        grade=partial(_grade, problem=problem),
    )


async def _grade(room, *, problem: Problem):
    return await problems.grade(room, problem)
