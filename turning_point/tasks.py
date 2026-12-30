"""Join the practice problems to the search and the exam, which know nothing about them."""

from __future__ import annotations

import re
from functools import partial

from . import problems
from .agent import Attempt
from .engine import EngineError
from .problems import Problem
from .problems.base import RUNBOOK
from .search import Task
from .solve import Incident, State


def task(problem: Problem, image: str) -> Task:
    async def arm(room, problem=problem):
        await problems.arm(room, problem)

    async def brief(room, problem=problem):
        """The problem, with the runbook at hand, as an operator on duty would have it."""
        page = await room.run(f"cat {RUNBOOK}")
        if page.code:
            raise EngineError(f"the room has no runbook: {page.output}")
        return f"{problem.prompt}\n\n{page.output.strip()}"

    def offers(attempt, problem=problem):
        return offered(problem, attempt)

    return Task(
        name=f"{problem.family}-{problem.seed}",
        image=image,
        arm=arm,
        brief=brief,
        ready=problems.wait_ready,
        offers=offers,
        grade=partial(_grade, problem=problem),
    )


async def _grade(room, *, problem: Problem):
    return await problems.grade(room, problem)


def offered(problem: Problem, attempt: Attempt) -> list[str]:
    """The next command of each rival way, once the agent can know enough to choose.

    Before it has looked, or while a command holds a value it has not seen, the right next step is to look.
    Offering the answer earlier would teach it to guess.
    """
    done = [step.action.command for step in attempt.steps]
    seen = "\n".join(message["content"] for message in attempt.messages)
    ways = problems.actions(problem).values()
    acts = {command for way in ways for command in way}
    looks = [one for one in problems.fix(problem) + problems.files_fix(problem) if one not in acts]
    look = next(([one] for one in looks if one not in done), [])
    if not problems.looked_first(problem, done):
        return look
    steps = [next((one for one in way if one not in done), None) for way in ways]
    ready = [one for one in dict.fromkeys(steps) if one and all(value in seen for value in _values(one))]
    return ready if len(ready) == len(set(filter(None, steps))) else [*ready, *look]


def _values(command: str) -> list[str]:
    """Numbers and names in a command that only the machine can tell."""
    return [word for word in command.split() if re.search(r"\d{3}|_", word)]


def _long_line(state: State, most: int = 2) -> str | None:
    """A blocked line grows by one with every order to run the same thing again, without end.

    Runs that wait together go through together, or are thrown away together by a restart.
    """
    lines = [service.get("line") or [] for service in state["services"].values()]
    return f"more than {most} runs wait in one line" if any(len(line) > most for line in lines) else None


def incident(problem: Problem, image: str) -> Incident:
    """The same problem, as the solver needs it."""

    async def arm(room):
        await problems.arm(room, problem)

    async def passes(room):
        return (await problems.grade(room, problem)).passed

    return Incident(
        name=f"{problem.family}-{problem.seed}",
        image=image,
        moves=problems.moves(problem),
        arm=arm,
        ready=problems.wait_ready,
        state=partial(problems.settle, problem=problem),
        beyond_repair=partial(problems.beyond_repair, problem),
        passes=passes,
        too_far=_long_line if problem.family == "held_lock" else lambda state: None,
    )
