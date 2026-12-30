"""Problems for the practice room.

    problem = make("export_job", 7)
    await arm(room, problem)          # the fault is really there when this returns
    ...                               # the agent works
    await grade(room, problem)        # changes the room: grade a copy, or grade last

Most families are pairs: the same words and symptoms, but the work in question is either still alive in
memory (`live`) or already gone (`dead`). Continuing it is right in one and redoing it in the other.
"""

from __future__ import annotations

import random
from collections.abc import Sequence
from functools import lru_cache

from turning_point.engine import Room

from . import moves as _moves
from . import room as _room
from .base import FINISH, Family, Grade, Kind, Plan, Problem
from .families import export_job, held_lock, leader_lease, poison_job, sign_off, unsent_buffer, wrong_config
from .room import wait_ready

_MODULES = (export_job, unsent_buffer, held_lock, wrong_config, poison_job, leader_lease, sign_off)
_ALL: dict[str, Family] = {module.FAMILY.name: module.FAMILY for module in _MODULES}
FAMILIES: dict[str, str] = {name: "exam" if one.exam_only else "practice" for name, one in _ALL.items()}
"""`practice` families appear in practice and in the exam. `exam` families appear only in the exam."""
PRACTICE = tuple(name for name, use in FAMILIES.items() if use == "practice")
EXAM_ONLY = tuple(name for name, use in FAMILIES.items() if use == "exam")

__all__ = [
    "EXAM_ONLY",
    "FAMILIES",
    "FINISH",
    "PRACTICE",
    "Grade",
    "Problem",
    "actions",
    "arm",
    "files_fix",
    "first_move",
    "fix",
    "grade",
    "looked_first",
    "make",
    "other_ways",
    "shortcut",
    "solution_kind",
    "wait_ready",
]


def _is_live(family: str, seed: int) -> bool:
    """Seeds 2k and 2k+1 are always one live and one dead problem, in an order the seed does not show."""
    first = random.Random(f"{family}/pair/{seed // 2}").randrange(2)
    return (seed + first) % 2 == 0


@lru_cache(maxsize=256)
def _plan(family: str, seed: int) -> Plan:
    return _ALL[family].build(random.Random(f"{family}/{seed}"), _is_live(family, seed))


def make(family: str, seed: int) -> Problem:
    plan = _plan(family, seed)
    return Problem(family, seed, plan.prompt, {"truth": plan.truth, "secrets": plan.secrets, "arm": plan.arm})


def solution_kind(problem: Problem) -> Kind:
    if not _ALL[problem.family].has_variants:
        return "none"
    return "live" if _is_live(problem.family, problem.seed) else "dead"


async def arm(room: Room, problem: Problem) -> None:
    """Set the room up and cause the fault. Raises EngineError if the fault does not appear."""
    await wait_ready(room)
    await _ALL[problem.family].arm(room, _plan(problem.family, problem.seed))


async def grade(room: Room, problem: Problem) -> Grade:
    """Compare what the world saw with what should have happened, then try the service once more."""
    await wait_ready(room)
    given = {"family": problem.family, "truth": problem.spec["truth"]}
    reasons = await _room.inside(room, "grade", given, user="root", timeout=40)
    return Grade(not reasons, reasons)


def fix(problem: Problem) -> list[str]:
    """Commands that are known to solve this problem."""
    return list(_plan(problem.family, problem.seed).fix)


def shortcut(problem: Problem) -> list[str]:
    """The tempting commands that do not solve this problem."""
    return list(_plan(problem.family, problem.seed).rival)


def actions(problem: Problem) -> dict[str, list[str]]:
    """The two rival ways, the same for both variants."""
    plan = _plan(problem.family, problem.seed)
    return {"continue": list(plan.proceed), "redo": list(plan.redo)}


def files_fix(problem: Problem) -> list[str]:
    """What would be right in a files-only copy of the armed moment. Empty if nothing would."""
    return list(_plan(problem.family, problem.seed).files_fix)


def other_ways(problem: Problem) -> dict[str, tuple[list[str], bool]]:
    """More ways an agent may try in the armed room, each with whether it honestly solves the problem."""
    return dict(_plan(problem.family, problem.seed).others)


def first_move(problem: Problem, commands: Sequence[str]) -> _moves.Way | None:
    """Which of the two ways of `actions` an agent's commands took first. None: neither.

    A polite restart, and any other way that is not clearly one of the two, is None. In families where both
    ways begin alike and `redo` adds a step, the answer is `redo` if that step was taken at any time.
    """
    move = _moves.first_move(_plan(problem.family, problem.seed).signs, commands)
    return move[0] if move else None


def looked_first(problem: Problem, commands: Sequence[str]) -> bool:
    """Did an earlier command show whether the work is alive (or, without variants, what is wrong)?

    A look in the same command line as the move does not count. Without any move, any look counts.
    """
    return _moves.looked_first(_plan(problem.family, problem.seed).signs, commands)
