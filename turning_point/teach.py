"""Turn solved incidents into lessons.

The student makes its own attempts. Before each of its steps we read which position the machine is in, and
look that position up in the solved table. The table knows the right next command, and also the command that
somebody would teach who had tried them all in files-only copies. Both lessons belong to one conversation.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass

from .agent import Attempt, begin, next_action, stuck, take
from .engine import Engine
from .model import Message, Model
from .search import Plan, Task, draw_seed
from .solve import Incident, Table, fingerprint

log = logging.getLogger(__name__)

STOP = "DONE"


@dataclass(frozen=True)
class Turn:
    """The moment before one step of an attempt: what the student had been told, and where the machine was."""

    step: int
    messages: list[Message]
    commands: list[str]
    key: str
    said: str
    """What the student did next, right or wrong."""


async def follow(
    engine: Engine, model: Model, task: Task, incident: Incident, plan: Plan, seed: int
) -> tuple[list[Turn], bool]:
    """One attempt of the student, with the position before every step. Also: did it pass?"""
    room = await engine.start(task.image)
    turns: list[Turn] = []
    try:
        await task.ready(room)
        await task.arm(room)
        talk = begin(await task.brief(room))
        while not talk.done and len(talk.steps) < plan.max_steps and not stuck(talk):
            await incident.settle(room)
            key = fingerprint(await incident.state(room))
            before, done = talk.copy(), commands(talk)
            await room.hold()
            action = await next_action(
                model,
                talk.messages,
                seed=draw_seed(task.name, seed, "follow", len(talk.steps)),
                temperature=plan.temperature,
            )
            await room.go()
            turns.append(Turn(len(talk.steps), before.messages, done, key, action.text))
            await take(room, talk, action)
        return turns, (await task.grade(room)).passed
    finally:
        await room.close()


def commands(talk: Attempt) -> list[str]:
    return [step.action.command for step in talk.steps if step.action.kind == "run"]


@dataclass(frozen=True)
class Lesson:
    """One conversation, and the next step each kind of copy would teach. None: it has nothing to teach."""

    task: str
    step: int
    messages: list[Message]
    whole: str | None
    files: str | None
    said: str
    blunder: bool
    """The student's own next command threw a win away."""

    def to_dict(self) -> dict:
        return asdict(self)


MayKnow = Callable[[Turn, str], bool]
"""Can the student know enough to choose this command? Teaching it earlier would teach it to guess."""


def lesson(task: str, table: Table, turn: Turn, look: str | None, may_know: MayKnow) -> Lesson | None:
    """Look one turn up. None when the table does not hold the position, or it can no longer be won.

    `look` is the next thing worth looking at. It is the lesson of both kinds of copy while the student cannot
    yet know which command is right.
    """
    keys = {fingerprint(one.state): one for one in table.positions}
    here = keys.get(turn.key)
    if here is None or here.wins_in is None:
        return None
    cut = None if here.after_cut is None else table.positions[here.after_cut]

    def teach(passes: bool | None, best: list[str]) -> str | None:
        if passes:
            return STOP
        known = [move for move in best if may_know(turn, move)]
        return known[0] if known else look if best else None

    said = turn.said.split("```bash\n")[-1].removesuffix("\n```").strip()
    to = here.after.get(said)
    return Lesson(
        task,
        turn.step,
        turn.messages,
        teach(here.passes, table.best(here.id)),
        None if cut is None else teach(cut.passes, table.best(cut.id)),
        turn.said,
        to is not None and table.positions[to].wins_in is None,
    )


@dataclass
class Tally:
    """What the lessons of many attempts look like, before any training."""

    turns: int = 0
    off_the_map: int = 0
    already_lost: int = 0
    same: int = 0
    differ: int = 0
    files_silent: int = 0
    blunders: int = 0


def tally(found: Iterable[tuple[Table, Turn, Lesson | None]]) -> Tally:
    out = Tally()
    for table, turn, one in found:
        out.turns += 1
        if one is None:
            known = turn.key in {fingerprint(place.state) for place in table.positions}
            out.already_lost += known
            out.off_the_map += not known
            continue
        out.blunders += one.blunder
        out.files_silent += one.files is None
        out.same += one.files is not None and one.files == one.whole
        out.differ += one.files is not None and one.files != one.whole
    return out
