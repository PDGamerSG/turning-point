"""Turn solved incidents into lessons.

The student makes its own attempts. Before each of its steps we read which position the machine is in, and
look that position up in the solved table. The table knows the right next command, and also the command that
somebody would teach who had tried them all in files-only copies. Both lessons belong to one conversation.
"""

from __future__ import annotations

import logging
import random
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, replace

from .agent import Attempt, Plan, Task, begin, draw_seed, next_action, parse, stuck, take
from .engine import Engine
from .model import Message, Model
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


Guide = Callable[[Turn], str | None]
"""What to do in place of the student, or None to let it decide."""


async def follow(
    engine: Engine,
    model: Model,
    task: Task,
    incident: Incident,
    plan: Plan,
    seed: int,
    guide: Guide | None = None,
) -> tuple[list[Turn], bool]:
    """One attempt of the student, with the position before every step. Also: did it pass?"""
    room = await engine.start(task.image)
    turns: list[Turn] = []
    try:
        await task.ready(room)
        await task.arm(room)
        talk = begin(await task.brief(room))
        while not talk.done and len(talk.steps) < plan.max_steps and not stuck(talk):
            key = fingerprint(await incident.state(room))
            before, done = talk.copy(), commands(talk)
            here = Turn(len(talk.steps), before.messages, done, key, "")
            if step := guide(here) if guide else None:
                action = parse(as_action(step))
                turns.append(replace(here, said=action.text))
                await take(room, talk, action)
                continue
            await room.hold()
            action = await next_action(
                model,
                talk.messages,
                seed=draw_seed(task.name, seed, "follow", len(talk.steps)),
                temperature=plan.temperature,
            )
            await room.go()
            turns.append(replace(here, said=action.text))
            await take(room, talk, action)
        return turns, (await task.grade(room)).passed
    finally:
        await room.close()


def as_action(step: str) -> str:
    """A lesson in the words the student would use."""
    return step if step == STOP else f"```bash\n{step}\n```"


def agreed(look_up: Callable[[Turn], Lesson | None], dice: random.Random, share: float = 0.5) -> Guide:
    """Take over about half of the steps on which both kinds of copy teach the same.

    A student that never looks far enough never meets the later decisions. This leads it there. Where the two
    lessons part, it is on its own: guiding it there would favour one of them.
    """

    def guide(turn: Turn) -> str | None:
        found = look_up(turn)
        same = found and found.whole is not None and found.whole == found.files
        return found.whole if same and dice.random() < share else None

    return guide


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
    here = next((one for one in table.positions if fingerprint(one.state) == turn.key), None)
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
        to is not None and table.positions[to].proven_lost,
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
