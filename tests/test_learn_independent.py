"""Check the public learner against tiny machines whose entire future we can enumerate."""

from __future__ import annotations

import json
import random
from collections import deque
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from importlib import import_module
from importlib.util import find_spec
from itertools import combinations, product
from types import ModuleType
from typing import TYPE_CHECKING, Any

import pytest

from turning_point.check import incident, verdicts
from turning_point.engine import EngineError, Result
from turning_point.engine.fake import FakeEngine, FakeRoom, State
from turning_point.solve import Incident, Table

if TYPE_CHECKING:
    from turning_point.learn import Learned

type Word = tuple[str | None, ...]
MOVES = ("look", "finish")
INPUTS = (*MOVES, None)


@pytest.fixture(scope="module")
def learner() -> ModuleType:
    if find_spec("turning_point.learn") is None:
        pytest.skip("turning_point.learn has not landed yet")
    return import_module("turning_point.learn")


def search[T](start: T, step: Callable[[T, str | None], T], *, cuts: bool = True) -> Iterator[T]:
    """Breadth first, visiting each node in a graph or a product of graphs just once."""
    seen, todo = {start}, deque([start])
    while todo:
        here = todo.popleft()
        yield here
        for move in INPUTS if cuts else MOVES:
            there = step(here, move)
            if there not in seen:
                seen.add(there)
                todo.append(there)


@dataclass(frozen=True)
class Machine:
    # Columns are look, finish and a power cut. A lamp can be absent or shared by several states.
    edges: list[tuple[int, int, int]]
    passes: set[int]
    lamp: list[int] | None = None

    def step(self, at: int, move: str | None) -> int:
        return self.edges[at][INPUTS.index(move)]

    def follow(self, word: Word, at: int = 0) -> int:
        for move in word:
            at = self.step(at, move)
        return at

    def observe(self, at: int) -> tuple[int | None, bool]:
        return (self.lamp[at] if self.lamp else None, at in self.passes)

    def same(self, left: int, right: int) -> bool:
        def both(pair: tuple[int, int], move: str | None) -> tuple[int, int]:
            return self.step(pair[0], move), self.step(pair[1], move)

        return all(self.observe(a) == self.observe(b) for a, b in search((left, right), both))

    def classes(self) -> dict[int, int]:
        groups: dict[int, int] = {}
        for at in search(0, self.step):
            groups[at] = next((rep for rep in set(groups.values()) if self.same(at, rep)), at)
        return groups

    def distance(self, start: int) -> int | None:
        # No cut can be part of a repair, even if a cut alone would solve it.
        depth = {start: 0}
        for here in search(start, self.step, cuts=False):
            if here in self.passes:
                return depth[here]
            for move in MOVES:
                depth.setdefault(self.step(here, move), depth[here] + 1)
        return None

    def verdict(self, at: int, move: str) -> str:
        to = self.step(at, move)
        before, after = self.distance(at), self.distance(to)
        if before is not None and after is None:
            return "DANGER"
        if after == 0:
            return "SAFE"
        if self.same(at, to):
            return "NO EFFECT"
        if after is None:
            return "UNKNOWN"
        return "SAFE" if before is not None and after < before else "WIN KEPT"


class Trial:
    """A point holds the true node and the path. The state command can see only the lamp."""

    def __init__(self, machine: Machine, fail: Word | None = None) -> None:
        self.machine = machine
        self.grades: list[Word] = []
        self.fail = fail
        self.engine = FakeEngine(self.boot, self.shell)
        self.broken = incident(
            {"name": "toy", "moves": MOVES, "state": "lamp", "passes": "grade", "quiet_seconds": 0}
        )

    def boot(self, state: State) -> None:
        if state.disk:
            self.move(state, None)
        else:
            state.disk.update(node=0, path=())

    def move(self, state: State, move: str | None) -> None:
        state.disk["node"] = self.machine.step(state.disk["node"], move)
        state.disk["path"] += (move,)

    def shell(self, state: State, command: str, user: str) -> Result:
        at, path = state.disk["node"], state.disk["path"]
        if command == "lamp":
            lamp, _ = self.machine.observe(at)
            return Result(0, json.dumps({} if lamp is None else {"lamp": lamp}))
        if command == "grade":
            self.grades.append(path)
            state.disk.clear()  # Grading destroys this copy.
            if path == self.fail:
                raise EngineError("grade unavailable")
            return Result(int(at not in self.machine.passes), "")
        self.move(state, command)
        # A timeout in a healthy guest is a move. Neither its code nor the process table is an observation.
        return Result(124 if command == "finish" else 0, f"pg_stat_activity: hidden session {at}")

    async def learn(self, learner: ModuleType, extra: int) -> Learned:
        result = await learner.learn(self.engine, self.broken, extra=extra)
        assert not self.engine.moments and not self.engine.rooms
        return result


def labels(table: Table, at: int) -> dict[str, str]:
    """Ask the public verdict printer at each position. It always takes row zero as the start."""
    order = [at, *(p.id for p in table.positions if p.id != at)]
    index = {old: new for new, old in enumerate(order)}
    rows = [table.positions[i] for i in order]
    rows[0] = replace(rows[0], id=0, after={move: index[to] for move, to in rows[0].after.items()})
    return {move: label for move, label, _ in verdicts(replace(table, positions=rows))}


def check_witnesses(machine: Machine, answer: Learned) -> None:
    pairs = set(combinations(range(len(answer.table.positions)), 2))
    assert {tuple(sorted(key)) for key in answer.witnesses} == pairs, "missing witness"
    for (a, b), word in answer.witnesses.items():
        left, right = machine.follow(answer.access[a]), machine.follow(answer.access[b])
        if machine.observe(left) != machine.observe(right):
            assert not word
        assert machine.observe(machine.follow(word, left)) != machine.observe(machine.follow(word, right))


def compare(machine: Machine, answer: Learned, extra: int) -> tuple[bool, int]:
    """Compare every reachable pair, including paths that never occur in the learner's access map."""
    table, cert = answer.table, answer.certificate
    assert cert["certified"], cert["why_not"]
    assert cert["extra"] == extra and cert["states"] == len(table.positions)
    assert set(table.moves) == set(MOVES)
    assert set(answer.access) == set(range(len(table.positions)))
    check_witnesses(machine, answer)
    groups = machine.classes()
    inside = len(set(groups.values())) <= len(table.positions) + extra

    def step(pair: tuple[int, int], move: str | None) -> tuple[int, int]:
        node, row = pair
        learned = table.positions[row]
        target = learned.after_cut if move is None else learned.after[move]
        assert target is not None
        return machine.step(node, move), target

    for row, word in answer.access.items():
        pair = (0, 0)
        for move in word:
            pair = step(pair, move)
        assert pair[1] == row

    wrong = 0
    for node, row in search((0, 0), step):
        got = labels(table, row)
        wanted = {move: machine.verdict(node, move) for move in MOVES}
        wrong += sum(got[move] != wanted[move] for move in MOVES)
        if inside:
            assert got == wanted, ("wrong verdict", node, row, machine)
            assert groups[node] == groups[machine.follow(answer.access[row])], "wrong transition"
            position = table.positions[row]
            assert position.passes == (node in machine.passes)
            assert position.wins_in == machine.distance(node)
            assert position.proven_lost == (machine.distance(node) is None)
    return inside, wrong


def examples() -> Iterator[Machine]:
    rng = random.Random(417)
    for i in range(36):
        n = rng.randint(2, 6)
        edges = [(rng.randrange(n), rng.randrange(n), rng.randrange(n)) for _ in range(n)]
        yield Machine(
            edges,
            {j for j in range(n) if rng.randrange(3) == 0},
            [j % 2 for j in range(n)] if i % 2 else None,
        )
    # Random paths with a late win. Until the last input even the grade says nothing.
    for n in (5, 6, 7):
        chain = []
        for at in range(n - 1):
            advance = rng.choice(MOVES)
            chain.append((at + int(advance == "look"), at + int(advance == "finish"), 0))
        yield Machine([*chain, (n - 1, n - 1, 0)], {n - 1})


@pytest.mark.parametrize("extra", [0, 1])
async def test_every_verdict_inside_the_bound(learner: ModuleType, extra: int) -> None:
    inside = outside = wrong = 0
    for machine in examples():
        answer = await Trial(machine).learn(learner, extra)
        covered, differences = compare(machine, answer, extra)
        inside += covered
        outside += not covered
        wrong += not covered and bool(differences)
    print(f"extra={extra}: {inside} inside, {outside} outside, {wrong} outside with wrong verdicts")
    assert inside and outside and wrong


QUIET = Machine([(0, 0, 0)], set())
LATE = Machine([(0, 1, 0), (1, 2, 0), (2, 2, 2)], {2})
LAST = ("finish", "finish")


async def test_cut_is_an_input_but_never_a_repair(learner: ModuleType) -> None:
    # A cut exposes the only difference between rows 0 and 1. Neither can win without it.
    machine = Machine([(1, 0, 2), (1, 1, 1), (2, 2, 2)], {2})
    answer = await Trial(machine).learn(learner, 1)
    assert compare(machine, answer, 1) == (True, 0)
    assert (None,) in answer.witnesses.values()
    assert answer.table.positions[0].proven_lost
    assert all(row.needs_cut == row.passes for row in answer.table.positions)


async def test_the_process_table_is_not_an_observation(learner: ModuleType) -> None:
    # Every look prints a different hidden node. All inputs have exactly the same observable future.
    machine = Machine([(1, 0, 0), (2, 0, 1), (0, 1, 2)], set())
    answer = await Trial(machine).learn(learner, 1)
    assert compare(machine, answer, 1) == (True, 0)
    assert len(answer.table.positions) == 1


async def test_catch_a_dropped_witness(learner: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    learn = learner.learn

    async def drop(engine: FakeEngine, broken: Incident, **options: Any) -> Learned:
        answer = await learn(engine, broken, **options)
        answer.witnesses.popitem()
        return answer

    assert compare(LATE, await Trial(LATE).learn(learner, 1), 1) == (True, 0)
    monkeypatch.setattr(learner, "learn", drop)
    answer = await Trial(LATE).learn(learner, 1)
    with pytest.raises(AssertionError, match="missing witness"):
        compare(LATE, answer, 1)


async def test_catch_a_missing_last_layer(learner: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    # On the one-state table, W with extra=1 must test every length-two word, including cuts.
    learn = learner.learn

    async def skip(engine: FakeEngine, broken: Incident, *, extra: int) -> Learned:
        return await learn(engine, broken, extra=extra - 1)

    async def coverage() -> None:
        trial = Trial(QUIET)
        answer = await trial.learn(learner, 1)
        assert answer.certificate["certified"]
        assert not set(product(INPUTS, repeat=2)).difference(trial.grades), "untested last layer"

    await coverage()
    monkeypatch.setattr(learner, "learn", skip)
    with pytest.raises(AssertionError, match="untested last layer"):
        await coverage()


@pytest.mark.parametrize("fault", ["ignore mismatch", "accept failure"])
async def test_catch_false_agreement(
    learner: ModuleType, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    # Change only the learner's handling of one answer. The independent machine and grade log stay intact.
    learn = learner.learn
    failed = fault == "accept failure"
    machine = QUIET if failed else LATE

    async def overlook(engine: FakeEngine, broken: Incident, **options: Any) -> Learned:
        async def grade(room: FakeRoom) -> bool:
            path = room.state.disk["path"]
            if path != LAST:
                return await broken.passes(room)
            if failed:
                try:
                    return await broken.passes(room)
                except EngineError:
                    return False
            assert await broken.passes(room)
            return False

        return await learn(engine, replace(broken, passes=grade, check=None), **options)

    async def check() -> None:
        trial = Trial(machine, fail=LAST if failed else None)
        answer = await trial.learn(learner, 1)
        assert LAST in trial.grades
        if failed:
            assert not answer.certificate["certified"], "failed test was accepted"
            assert answer.certificate["why_not"] and trial.grades.count(LAST) >= 3
        else:
            assert answer.certificate["certified"]
            assert trial.grades.count(LAST) >= 2, "mismatch was not repeated"
            assert answer.table.positions[0].wins_in == 2, "mismatch was ignored"
            assert compare(machine, answer, 1) == (True, 0)

    await check()
    monkeypatch.setattr(learner, "learn", overlook)
    reason = "failed test was accepted" if failed else "mismatch was"
    with pytest.raises(AssertionError, match=reason):
        await check()


async def test_each_last_step_needs_only_its_own_identifier(learner: ModuleType) -> None:
    # The root passes. The two dark pairs need different witnesses. Most moves return to the root.
    machine = Machine(
        [(1, 2, 3), (1, 0, 0), (0, 0, 0), (4, 3, 0), (4, 0, 0)],
        {0},
        [0, 1, 1, 2, 2],
    )
    trial = Trial(machine)
    answer = await trial.learn(learner, 2)
    assert compare(machine, answer, 2) == (True, 0)
    assert len(answer.access) == 5 and answer.certificate["counterexamples"] >= 2

    # Every path through the extra states, plus one step, must be covered.
    inner = {
        access + mid
        for access in answer.access.values()
        for n in range(3)
        for mid in product(INPUTS, repeat=n)
    }
    cover = inner | {(*word, a) for word in inner for a in INPUTS}
    observed = set(trial.grades)
    assert cover <= observed
    # Each outer path must have a common observed distinction from every different inner row.
    for word in cover:
        at = machine.follow(word)
        for other in inner:
            to = machine.follow(other)
            if at != to and machine.observe(at) == machine.observe(to):
                assert any(
                    (*word, a) in observed
                    and (*other, a) in observed
                    and machine.observe(machine.step(at, a)) != machine.observe(machine.step(to, a))
                    for a in INPUTS
                )
    # Even with perfect prefix reuse, testing both witnesses everywhere would cost this much.
    full = {word + suffix for word in cover for suffix in {(), *answer.witnesses.values()}}
    assert trial.engine.made <= 0.75 * (3 + 4 * (len(full) - 1))
