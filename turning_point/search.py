"""Find out which actions matter: record one attempt, then try other next actions from every saved moment.

Nothing here knows what kind of machine or problem it works with.
"""

from __future__ import annotations

import asyncio
import logging
from collections import Counter
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from typing import Protocol

from .agent import Action, Attempt, begin, next_action, run_attempt, take
from .engine import Engine, EngineError, Keep, Moment, Room
from .model import Model
from .stats import fisher

log = logging.getLogger(__name__)


class Verdict(Protocol):
    passed: bool


@dataclass(frozen=True)
class Task:
    """One problem, as this module needs it."""

    name: str
    prompt: str
    image: str
    arm: Callable[[Room], Awaitable[None]]
    ready: Callable[[Room], Awaitable[None]]
    grade: Callable[[Room], Awaitable[Verdict]]


@dataclass(frozen=True)
class Plan:
    samples: int = 4
    """Next actions drawn from the model at every saved moment. Each one is played to the end once."""
    fresh: int = 4
    """Further copies, not used for choosing, that check the chosen actions."""
    max_steps: int = 8
    temperature: float = 0.8


@dataclass
class Recording:
    """One attempt. `moments[t]` and `talks[t]` are the machine and the conversation before step t."""

    moments: list[Moment]
    talks: list[Attempt]
    attempt: Attempt
    passed: bool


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

    def to_dict(self) -> dict:
        return {
            "task": self.task,
            "step": self.step,
            "keep": self.keep,
            "messages": self.talk.messages,
            "taken": self.taken.text,
            "candidates": [{**vars(one), "action": one.action.text} for one in self.candidates],
        }


@dataclass
class Findings:
    task: str
    passed: bool
    attempt: Attempt
    choices: list[Choice] = field(default_factory=list)
    cost: Counter[str] = field(default_factory=Counter)
    """Agent steps spent per kind of copy. The recorded attempt counts for every kind."""
    no_result: Counter[str] = field(default_factory=Counter)


async def record(engine: Engine, model: Model, task: Task, plan: Plan, seed: int) -> Recording:
    room = await engine.start(task.image)
    moments: list[Moment] = []
    try:
        await task.ready(room)
        await task.arm(room)
        talk = begin(task.prompt)
        talks: list[Attempt] = []
        while not talk.done and len(talk.steps) < plan.max_steps:
            await room.flush()
            await room.hold()
            moments.append(await room.save(f"{task.name}-{len(moments)}"))
            talks.append(talk.copy())
            action = await next_action(
                model, talk.messages, seed=seed + len(talk.steps), temperature=plan.temperature
            )
            await room.go()
            await take(room, talk, action)
        return Recording(moments, talks, talk, (await task.grade(room)).passed)
    except BaseException:
        await drop_all(engine, moments)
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
                task.prompt,
                start=talk,
                max_steps=plan.max_steps,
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
        steps = range(len(recording.moments))
        drawn = await asyncio.gather(
            *(_draw(model, recording.talks[t], plan, seed + 1000 * t) for t in steps)
        )

        async def trials(jobs: list[tuple[int, Action, Keep, int]], fresh: bool) -> list[Trial]:
            return await asyncio.gather(
                *(
                    play(engine, model, task, plan, recording, t, action, keep, number, fresh)
                    for t, action, keep, number in jobs
                )
            )

        first = [
            (t, action, keep, seed + 1000 * t + 100 * i + 10)
            for t in steps
            for i, action in enumerate(drawn[t])
            for keep in keeps
        ]
        table = {
            (t, keep): _group(recording.attempt.steps[t].action, drawn[t]) for t in steps for keep in keeps
        }
        _count(found, table, await trials(first, fresh=False))

        again = [
            (t, one.action, keep, seed + 1000 * t + 100 * i + 510)
            for (t, keep), rows in table.items()
            for one in worth_checking(list(rows.values()), recording.attempt.steps[t].action)
            for i in range(plan.fresh)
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
        await drop_all(engine, recording.moments)


async def drop_all(engine: Engine, moments: Sequence[Moment]) -> None:
    await asyncio.gather(*(engine.drop(one) for one in moments))


async def _draw(model: Model, talk: Attempt, plan: Plan, seed: int) -> list[Action]:
    return list(
        await asyncio.gather(
            *(
                next_action(model, talk.messages, seed=seed + 1 + i, temperature=plan.temperature)
                for i in range(plan.samples)
            )
        )
    )


def _group(taken: Action, drawn: Sequence[Action]) -> dict[str, Candidate]:
    return {one.text: Candidate(one) for one in (taken, *drawn)}


def _count(found: Findings, table: dict[tuple[int, Keep], dict[str, Candidate]], trials: list[Trial]) -> None:
    for trial in trials:
        found.cost[trial.keep] += trial.cost
        if trial.passed is None:
            found.no_result[trial.keep] += 1
            continue
        one = table[trial.step, trial.keep][trial.action.text]
        if trial.fresh:
            one.fresh_copies += 1
            one.fresh_passes += trial.passed
        else:
            one.copies += 1
            one.passes += trial.passed


def worth_checking(candidates: list[Candidate], taken: Action) -> list[Candidate]:
    """The most promising action and, to compare it with, the one the attempt really took.

    Nothing passed at all: there is nothing to teach here, so no copies are spent.
    """
    best = max(candidates, key=lambda one: (one.passes / one.copies if one.copies else 0.0, one.copies))
    if best.passes == 0:
        return []
    others = [one for one in candidates if one.action.text == taken.text and one is not best]
    return [best, *others]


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
