"""Join the practice problems to the search and the exam, which know nothing about them."""

from __future__ import annotations

from functools import partial

from . import problems
from .engine import EngineError
from .problems import Problem
from .problems.base import RUNBOOK
from .search import Task


def task(problem: Problem, image: str) -> Task:
    async def arm(room, problem=problem):
        await problems.arm(room, problem)

    async def brief(room, problem=problem):
        """The problem, with the runbook at hand, as an operator on duty would have it."""
        page = await room.run(f"cat {RUNBOOK}")
        if page.code:
            raise EngineError(f"the room has no runbook: {page.output}")
        return f"{problem.prompt}\n\n{page.output.strip()}"

    return Task(
        name=f"{problem.family}-{problem.seed}",
        image=image,
        arm=arm,
        brief=brief,
        ready=problems.wait_ready,
        grade=partial(_grade, problem=problem),
    )


async def _grade(room, *, problem: Problem):
    return await problems.grade(room, problem)
