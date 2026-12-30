"""Find out which actions matter: record one attempt, then try other next actions from every saved moment.

Nothing here knows what kind of machine or problem it works with.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
from collections import Counter
from collections.abc import Awaitable, Callable, Iterable, Sequence
from dataclasses import dataclass, field
from typing import Protocol

from .agent import Action, Attempt, begin, next_action, run_attempt, stuck, take
from .engine import Engine, EngineError, Keep, Moment, Room
from .model import Model
from .stats import fisher

log = logging.getLogger(__name__)


def draw_seed(*parts: object) -> int:
    """A seed for the model that belongs to exactly this draw, whatever else is drawn."""
    return int.from_bytes(hashlib.sha256("/".join(map(str, parts)).encode()).digest()[:4]) >> 1


class Verdict(Protocol):
    passed: bool


@dataclass(frozen=True)
class Task:
    """One problem, as this module needs it."""

    name: str
    image: str
    arm: Callable[[Room], Awaitable[None]]
    brief: Callable[[Room], Awaitable[str]]
    """What the agent is told, once the room is armed."""
    ready: Callable[[Room], Awaitable[None]]
    offers: Callable[[Attempt], list[str]]
    """Commands worth trying next, besides what the model proposes. The copies decide which are right."""
    grade: Callable[[Room], Awaitable[Verdict]]


@dataclass(frozen=True)
class Plan:
    samples: int = 4
    """Next actions drawn from the model at every saved moment. Each one is played to the end once."""
    fresh: int = 4
    """Further copies, not used for choosing, that check the chosen actions."""
    max_steps: int = 8
    moments: tuple[int, ...] | None = None
    """Steps before which the machine is saved and other actions are tried. None: before every step."""
    follow: int | None = None
    """Steps the model may still take in a copy. None: as many as the whole attempt has left."""

    def last_step(self, step: int) -> int:
        return self.max_steps if self.follow is None else min(self.max_steps, step + 1 + self.follow)

    temperature: float = 0.8


@dataclass
class Recording:
    """One attempt. `moments[t]` and `talks[t]` are the machine and the conversation before step t.

    An attempt is recorded only as far as there are moments to save. `passed` is None when it was cut short.
    """

    moments: dict[int, Moment]
    talks: dict[int, Attempt]
    attempt: Attempt
    passed: bool | None


@dataclass(frozen=True)
class Trial:
    """One copy played to its end. `passed` is None when the machinery failed: that is no result."""

    step: int
    action: Action
    keep: Keep
    passed: bool | None
    cost: int
    fresh: bool = False


@dataclass
class Candidate:
    action: Action
    passes: int = 0
    copies: int = 0
    fresh_passes: int = 0
    fresh_copies: int = 0


@dataclass
class Choice:
    """What we measured about the possible next actions at one moment, with one kind of copy."""

    task: str
    step: int
    keep: Keep
    talk: Attempt
    taken: Action
    candidates: list[Candidate]

    @property
    def passes(self) -> int:
        return sum(one.passes for one in self.candidates)

    @property
    def copies(self) -> int:
        return sum(one.copies for one in self.candidates)


@dataclass
class Findings:
    task: str
    passed: bool | None
    attempt: Attempt
    choices: list[Choice] = field(default_factory=list)
    cost: Counter[str] = field(default_factory=Counter)
    """Agent steps spent per kind of copy. The recorded attempt counts for every kind."""
    no_result: Counter[str] = field(default_factory=Counter)


async def record(engine: Engine, model: Model, task: Task, plan: Plan, seed: int) -> Recording:
    room = await engine.start(task.image)
    moments: dict[int, Moment] = {}
    end = plan.max_steps if plan.moments is None else max(plan.moments) + 1
    try:
        await task.ready(room)
        await task.arm(room)
        talk = begin(await task.brief(room))
        talks: dict[int, Attempt] = {}
        while not talk.done and len(talk.steps) < end and not stuck(talk):
            step = len(talk.steps)
            await room.flush()
            await room.hold()
            if plan.moments is None or step in plan.moments:
                moments[step] = await room.save(f"{task.name}-{step}")
                talks[step] = talk.copy()
            action = await next_action(
                model,
                talk.messages,
                seed=draw_seed(task.name, seed, "record", len(talk.steps)),
                temperature=plan.temperature,
            )
            await room.go()
            await take(room, talk, action)
        whole = plan.moments is None or talk.done
        return Recording(moments, talks, talk, (await task.grade(room)).passed if whole else None)
    except BaseException:
        await drop_all(engine, moments.values())
        raise
    finally:
        await room.close()


async def play(
    engine: Engine,
    model: Model,
    task: Task,
    plan: Plan,
    recording: Recording,
    step: int,
    action: Action,
    keep: Keep,
    seed: int,
    fresh: bool = False,
) -> Trial:
    """Open a copy of one moment, do one action, let the model finish, and grade the result.

    The action is decided before the copy exists, so the copy does not run on while a model thinks.
    """
    before = len(recording.talks[step].steps)
    talk = recording.talks[step].copy()
    try:
        room = await engine.open(recording.moments[step], keep=keep)
        try:
            if keep == "files":
                await task.ready(room)
            await take(room, talk, action)
            talk = await run_attempt(
                room,
                model,
                "",
                start=talk,
                max_steps=plan.last_step(step),
                seed=seed,
                temperature=plan.temperature,
            )
            passed = (await task.grade(room)).passed
        finally:
            await room.close()
    except EngineError as error:
        log.warning("no result: %s step %d (%s): %s", task.name, step, keep, error)
        return Trial(step, action, keep, None, len(talk.steps) - before, fresh)
    return Trial(step, action, keep, passed, len(talk.steps) - before, fresh)


async def explore(
    engine: Engine, model: Model, task: Task, plan: Plan, *, seed: int, keeps: Sequence[Keep] = ("whole",)
) -> Findings:
    """Record one attempt and measure the choices at each of its steps.

    With several `keeps`, every kind of copy gets the same moments, the same next actions and the same
    seeds. Only what the copy kept differs.
    """
    recording = await record(engine, model, task, plan, seed)
    try:
        found = Findings(task.name, recording.passed, recording.attempt)
        steps = list(recording.moments)
        drawn = await asyncio.gather(
            *(_draw(model, recording.talks[t], plan, (task.name, seed, t)) for t in steps)
        )
        tried = {
            t: _with_offers(actions, task.offers(recording.talks[t]))
            for t, actions in zip(steps, drawn, strict=True)
        }

        async def trials(jobs: list[tuple[int, Action, Keep, int]], fresh: bool) -> list[Trial]:
            return await asyncio.gather(
                *(
                    play(engine, model, task, plan, recording, t, action, keep, number, fresh)
                    for t, action, keep, number in jobs
                )
            )

        first = [
            (t, action, keep, draw_seed(task.name, seed, "first", t, i))
            for t in steps
            for i, action in enumerate(tried[t])
            for keep in keeps
        ]
        table = {
            (t, keep): _group(recording.attempt.steps[t].action, tried[t]) for t in steps for keep in keeps
        }
        _count(found, table, await trials(first, fresh=False))

        # Every kind of copy checks what looked best in any of them. If each checked only its own favourite,
        # the clearest contradictions between them would never be measured.
        checked = {
            t: worth_checking(
                [list(table[t, keep].values()) for keep in keeps], recording.attempt.steps[t].action
            )
            for t in steps
        }
        again = [
            (t, action, keep, draw_seed(task.name, seed, "fresh", t, i))
            for t in steps
            for action in checked[t]
            for i in range(plan.fresh)
            for keep in keeps
        ]
        _count(found, table, await trials(again, fresh=True))

        found.choices = [
            Choice(
                task.name, t, keep, recording.talks[t], recording.attempt.steps[t].action, list(rows.values())
            )
            for (t, keep), rows in table.items()
        ]
        for keep in keeps:
            found.cost[keep] += len(recording.attempt.steps)
        return found
    finally:
        await drop_all(engine, recording.moments.values())


async def drop_all(engine: Engine, moments: Iterable[Moment]) -> None:
    await asyncio.gather(*(engine.drop(one) for one in moments))


async def _draw(model: Model, talk: Attempt, plan: Plan, where: tuple) -> list[Action]:
    return list(
        await asyncio.gather(
            *(
                next_action(
                    model, talk.messages, seed=draw_seed(*where, "draw", i), temperature=plan.temperature
                )
                for i in range(plan.samples)
            )
        )
    )


def _with_offers(drawn: list[Action], offers: list[str]) -> list[Action]:
    """Offered commands join what the model proposed, unless it proposed the same itself."""
    known = {decision(one) for one in drawn}
    offered = [Action("run", f"```bash\n{one}\n```", one) for one in offers]
    return [*drawn, *(one for one in offered if decision(one) not in known)]


def decision(action: Action) -> tuple[str, str]:
    """What an action does, however the model explained it."""
    return action.kind, action.command


def _group(taken: Action, drawn: Sequence[Action]) -> dict[tuple[str, str], Candidate]:
    rows: dict[tuple[str, str], Candidate] = {}
    for one in (taken, *drawn):
        rows.setdefault(decision(one), Candidate(one))
    return rows


Table = dict[tuple[int, Keep], dict[tuple[str, str], Candidate]]


def _count(found: Findings, table: Table, trials: list[Trial]) -> None:
    for trial in trials:
        found.cost[trial.keep] += trial.cost
        if trial.passed is None:
            found.no_result[trial.keep] += 1
            continue
        one = table[trial.step, trial.keep][decision(trial.action)]
        if trial.fresh:
            one.fresh_copies += 1
            one.fresh_passes += trial.passed
        else:
            one.copies += 1
            one.passes += trial.passed


def worth_checking(views: Sequence[list[Candidate]], taken: Action) -> list[Action]:
    """The most promising action in each view, and the one the attempt really took to compare them with.

    When every copy passed, or none did, the choice made no difference and there is nothing to teach.
    No copies are spent on checking that.
    """
    counted = [one for candidates in views for one in candidates]
    if sum(one.passes for one in counted) in (0, sum(one.copies for one in counted)):
        return []
    found: dict[tuple[str, str], Action] = {}
    for candidates in views:
        best = max(candidates, key=lambda one: (one.passes / one.copies if one.copies else 0.0, one.copies))
        if best.passes:
            found.setdefault(decision(best.action), best.action)
    found.setdefault(decision(taken), taken)
    return list(found.values())


@dataclass(frozen=True)
class TurningPoint:
    """The step (counted from 0) after which the same agent rarely passed any more."""

    step: int
    before: tuple[int, int]
    after: tuple[int, int]
    chance: float


def turning_point(
    values: Sequence[tuple[int, int]], passed: bool, *, limit: float = 0.05
) -> TurningPoint | None:
    """Where a failed attempt was lost, or None when the counts do not carry a claim.

    `values[t]` is (passes, copies) from the moment before step t. The end of a failed attempt needs no
    copies: it counts as failed in as many copies as the moment before it had. The limit is shared
    between all steps, because we look at every one of them.
    """
    if passed or not values:
        return None
    rows = [*values, (0, values[-1][1])]
    found = [
        TurningPoint(t, rows[t], rows[t + 1], fisher(*rows[t], *rows[t + 1]))
        for t in range(len(values))
        if rows[t][1] and rows[t + 1][1]
    ]
    best = min(found, key=lambda one: one.chance, default=None)
    return best if best and best.chance <= limit / len(values) else None
