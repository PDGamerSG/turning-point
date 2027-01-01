"""Learn which copies behave alike under the commands and the power cut.

The observation tree records the description and the grade at every prefix.
As in L# we keep one access word for each state we can tell apart. A shared
suffix with different observations is evidence that two words are apart.

The Wp test covers every sequence if the machine is deterministic under
these inputs and has at most `extra` more distinguishable states than we found.
Testing cannot establish that bound.
"""

from __future__ import annotations

import argparse
import asyncio
import itertools
import json
import logging
import os
import random
import sys
import time
from collections import deque
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Self

from . import check
from .engine import Engine, EngineError, Moment, Room
from .engine.base import to_the_end
from .solve import LOOKS, Incident, Position, State, Table, together, walk_forwards, work_backwards

CUT = None
Word = tuple[str | None, ...]
Observation = tuple[str, bool]
Points = tuple[Moment, ...]
Witnesses = dict[tuple[int, int], Word]


@dataclass
class Learned:
    table: Table
    witnesses: Witnesses
    access: dict[int, Word]
    certificate: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "table": self.table.to_dict(),
            "witnesses": [
                {"left": i, "right": j, "word": list(word)} for (i, j), word in self.witnesses.items()
            ],
            "access": {str(i): list(word) for i, word in self.access.items()},
            "certificate": self.certificate,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        return cls(
            Table.from_dict(data["table"]),
            {(w["left"], w["right"]): tuple(w["word"]) for w in data["witnesses"]},
            {int(i): tuple(word) for i, word in data["access"].items()},
            data["certificate"],
        )


class _NoAnswer(Exception):
    """An observation or a required test could not be trusted."""


def _way(word: Word, names: dict[str, str] | None = None) -> str:
    def say(move: str | None) -> str:
        return "a power cut" if move is CUT else f"`{(names or {}).get(move, move)}`"

    return ", then ".join(map(say, word)) or "the start"


class _Changed(_NoAnswer):
    def __init__(self, word: Word, saved: str, seen: str) -> None:
        super().__init__(f"after {_way(word)} the machine shows {saved} but its copy shows {seen}")
        self.word, self.saved, self.seen = word, saved, seen


class _Copies:
    """Own all rooms and points, including ones made just as a task is cancelled."""

    def __init__(
        self, engine: Engine, incident: Incident, rooms: int, max_machines: int, counts: dict[str, Any]
    ) -> None:
        self.engine, self.incident = engine, incident
        self.places = asyncio.Semaphore(rooms)
        self.size = len(getattr(engine, "members", {})) or 1
        self.limit = max_machines
        self.opening = 0
        self.counts = counts
        self.rooms: dict[str, Room] = {}
        self.points: dict[str, Moment] = {}

    async def _open(self, point: Moment | None, cut: bool) -> Room:
        if self.counts["machines"] + self.opening + self.size > self.limit:
            raise _NoAnswer(f"the machine limit is {self.limit}")
        self.opening += self.size
        try:
            if point is None:
                begin = self.incident.begin
                room = await (begin(self.engine) if begin else self.engine.start(self.incident.image))
            else:
                room = await self.engine.open(point, keep="files" if cut else "whole")
        finally:
            self.opening -= self.size
        self.counts["machines"] += self.size
        self.rooms[room.id] = room
        return room

    async def _retry[T](self, what: str, action: Callable[[], Awaitable[T]]) -> T:
        for attempt in range(3):
            try:
                return await action()
            except (EngineError, TimeoutError) as error:
                self.counts["failed"] += 1
                why = f"{what}: {str(error) or type(error).__name__}"
                logging.warning("%s", why)
                if attempt == 2:
                    raise _NoAnswer(f"{why} (three attempts)") from error
        raise AssertionError("no attempt made")

    async def _close(self, room: Room) -> None:
        # Retry only the close. Repeating the work here could erase a conflicting grade.
        await self._retry(f"closing {room.id}", room.close)
        del self.rooms[room.id]

    async def _try[T](
        self, point: Moment | None, work: Callable[[Room], Awaitable[T]], what: str, *, cut: bool = False
    ) -> T:
        async def once() -> T:
            room = await to_the_end(self._open(point, cut))
            try:
                return await work(room)
            finally:
                await to_the_end(self._close(room))

        async with self.places:
            return await self._retry(what, once)

    async def _save(self, room: Room) -> Moment:
        point = await room.save(f"{self.incident.name}-learn")
        self.points[point.id] = point
        self.counts["points_kept_at_most"] = max(self.counts["points_kept_at_most"], len(self.points))
        return point

    async def _look(self, room: Room) -> str:
        # JSON distinguishes false from 0, even though Python equates them.
        return json.dumps(await self.incident.state(room), sort_keys=True)

    async def capture(
        self, word: Word, parent: Moment | None, expected: str | None = None
    ) -> tuple[str, Moment]:
        incident = self.incident
        cut = bool(word) and word[-1] is CUT

        async def move(room: Room) -> tuple[str, Moment]:
            if not word:
                if not incident.begin:
                    await incident.ready(room)
                    await incident.arm(room)
            else:
                command = word[-1]
                if command is CUT:
                    self.counts["steps"] += 1
                    await incident.ready(room)
                else:
                    # A whole copy may have aged since its point was graded.
                    assert expected is not None
                    seen = await self._look(room)
                    if seen != expected:
                        raise _Changed(word[:-1], expected, seen)
                    self.counts["steps"] += 1
                    await room.run(command, user=incident.user, timeout=incident.move_seconds)
            # As in Solver, the disk must be current before we can try a power cut.
            state = await self._look(room)
            for _ in range(LOOKS):
                await room.flush()
                before, state = state, await self._look(room)
                if before == state:
                    await room.hold()
                    return state, await to_the_end(self._save(room))
            raise EngineError("the state kept changing while files were written out")

        return await self._try(parent, move, f"trying {_way(word)}", cut=cut)

    async def grade(self, word: Word, state: str, point: Moment) -> Observation:
        async def check(room: Room) -> Observation:
            # Wait for this copy too. A restored clock or a new name can change what it shows.
            # At the root start() compares the independent readings before checking the original.
            seen = await self._look(room)
            if word and seen != state:
                raise _Changed(word, state, seen)
            passed = await self.incident.passes(room)
            if not isinstance(passed, bool):
                raise EngineError("`passes` gave no answer")
            return seen, passed

        return await self._try(point, check, f"grading after {_way(word)}")

    async def _remove(self, point: Moment) -> None:
        await self._retry(f"dropping {point.id}", lambda: self.engine.drop(point))
        del self.points[point.id]

    async def drop(self, points: Points) -> None:
        await together(self._remove(point) for point in points)

    async def clean(self) -> None:
        # A failure removing one must not cancel the removal of the others.
        closed = await asyncio.gather(*(self._close(r) for r in self.rooms.values()), return_exceptions=True)
        dropped = await asyncio.gather(
            *(self._remove(p) for p in self.points.values()), return_exceptions=True
        )
        for result in (*closed, *dropped):
            if isinstance(result, BaseException):
                raise result


class _Tree:
    """Keep observations forever. Keep points for the basis and a few of its children.

    Each repeat has its own tree of copies from the same armed machine. In
    particular, a repeat never takes a shortcut through another repeat's point.
    """

    def __init__(self, copies: _Copies, repeats: int, rooms: int, alphabet: Word) -> None:
        self.copies = copies
        self.repeats = repeats
        self.width = max(1, rooms // repeats)
        self.cache_limit = 3 * self.width
        self.alphabet = alphabet
        self.seen: dict[Word, Observation] = {}
        self.basis: dict[Word, Points] = {}
        self.frontier: dict[Word, Points] = {}

    def _record(self, word: Word, result: Observation) -> None:
        counts = self.copies.counts
        if word not in self.seen:
            self.seen[word] = result
            return
        counts["repeated"] += 1
        if self.seen[word] == result:
            return
        counts["conflicts"] += 1
        counts["traces"] = self.traces(word, self.seen[word], result)
        raise _NoAnswer(f"independent copies disagreed at {_way(word)}: {json.dumps(counts['traces'])}")

    def traces(self, word: Word, *ends: tuple[str, bool | None]) -> list[dict[str, Any]]:
        # A copy that already differs on arrival has no grade yet.
        prefix = [self.seen[word[:i]] for i in range(len(word))]
        return [
            {
                "word": list(word),
                "observations": [{"state": json.loads(s), "passes": g} for s, g in [*prefix, last]],
            }
            for last in ends
        ]

    async def start(self) -> None:
        state, root = await self.copies.capture((), None)
        self.basis[()] = (root,) * self.repeats
        for answer in await together(self.copies.grade((), state, root) for _ in range(self.repeats)):
            self._record((), answer)
        if self.seen[()][0] != state:
            raise _Changed((), state, self.seen[()][0])

    async def _step(self, word: Word, parents: Points) -> Points:
        async def one(parent: Moment) -> Moment:
            state, point = await self.copies.capture(word, parent, self.seen[word[:-1]][0])
            self._record(word, await self.copies.grade(word, state, point))
            return point

        return tuple(await together(one(p) for p in parents))

    async def promote(self, word: Word) -> None:
        self.basis[word] = self.frontier.pop(word, None) or await self._step(word, self.basis[word[:-1]])

    async def ask(self, words: Iterable[Word], mismatch: Callable[[Word], bool] | None = None) -> Word | None:
        """Visit only missing branches, depth first. Release a branch after its last child."""
        branches: dict[Word, dict[Word, None]] = {}
        roots: dict[Word, None] = {}
        for word in words:
            if word in self.seen:
                continue
            while word[:-1] not in self.basis:
                children = branches.setdefault(word[:-1], {})
                if word in children:
                    break
                children[word] = None
                word = word[:-1]
            else:
                roots[word] = None

        # Only these children can enter the basis in the next round.
        keep = set(
            itertools.islice(
                (r for r in roots if r not in self.frontier), self.cache_limit - len(self.frontier)
            )
        )
        wrong: Word | None = None

        async def visit(word: Word, parents: Points) -> None:
            nonlocal wrong
            points = self.frontier.get(word) or await self._step(word, parents)
            if word in keep:
                self.frontier[word] = points
            if mismatch and mismatch(word):
                wrong = word
            for child in branches.get(word, {}):
                if wrong:
                    break
                await visit(child, points)
            if mismatch and not wrong:
                # This branch passed. Its descendants have all been tested.
                self.frontier.pop(word, None)
            if word not in self.frontier:
                await self.copies.drop(points)

        for batch in itertools.batched(roots, self.width):
            await together(visit(word, self.basis[word[:-1]]) for word in batch)
            if wrong:
                return wrong
        return None

    def apart(self, left: Word, right: Word) -> Word | None:
        """Shortest common observed suffix with different answers, including the empty suffix."""
        queue: deque[Word] = deque([()])
        while queue:
            suffix = queue.popleft()
            a, b = left + suffix, right + suffix
            if self.seen[a] != self.seen[b]:
                return suffix
            for move in self.alphabet:
                if (*a, move) in self.seen and (*b, move) in self.seen:
                    queue.append((*suffix, move))
        return None


def _follow(table: Table, word: Word, at: int = 0) -> int:
    for move in word:
        here = table.positions[at]
        to = here.after_cut if move is CUT else here.after.get(move)
        if to is None:
            raise _NoAnswer(f"the table does not follow {_way(word)}")
        at = to
    return at


class _Learner:
    def __init__(self, tree: _Tree, extra: int, max_states: int) -> None:
        self.tree, self.extra, self.max_states = tree, extra, max_states
        self.incident = tree.copies.incident
        self.excluded: set[tuple[Word, Word]] = set()

    def _candidates(self, word: Word) -> list[Word]:
        possible = []
        for other in self.tree.basis:
            if (word, other) in self.excluded:
                continue
            if self.tree.apart(word, other) is None:
                possible.append(other)
            else:
                self.excluded.add((word, other))
        return possible

    async def _close(self) -> Table:
        """Give each child of the basis exactly one possible target."""
        tree = self.tree
        while True:
            index = {b: i for i, b in enumerate(tree.basis)}
            frontier = [(*b, a) for b in tree.basis for a in tree.alphabet if (*b, a) not in index]
            await tree.ask(frontier)
            questions = []
            for word in frontier:
                possible = self._candidates(word)
                if not possible:
                    if len(tree.basis) >= self.max_states:
                        raise _NoAnswer(f"the state limit is {self.max_states}")
                    await tree.promote(word)
                    break
                if len(possible) == 1:
                    index[word] = index[possible[0]]
                else:
                    # The two candidates disagree here, so at least one will be ruled out.
                    suffix = tree.apart(possible[0], possible[1])
                    assert suffix
                    questions.append(word + suffix)
            else:
                if questions:
                    await tree.ask(questions)
                    continue
                positions = []
                for b in tree.basis:
                    state, passed = tree.seen[b]
                    after = {a: index[(*b, a)] for a in self.incident.moves}
                    positions.append(
                        Position(
                            index[b],
                            json.loads(state),
                            len(b),
                            passed,
                            after=after,
                            after_cut=index[(*b, CUT)],
                        )
                    )
                return Table(self.incident.name, list(self.incident.moves), positions)

    def _witnesses(self) -> Witnesses:
        answers = {}
        for (i, a), (j, b) in itertools.combinations(enumerate(self.tree.basis), 2):
            suffix = self.tree.apart(a, b)
            assert suffix is not None
            answers[i, j] = suffix
        return answers

    def _identifiers(self, table: Table, witnesses: Iterable[Word]) -> list[list[Word]]:
        """Pick suffixes that tell each row from every other row in the proposed table."""
        outputs = [self.tree.seen[b] for b in self.tree.basis]

        def trace(at: int, suffix: Word) -> tuple[Observation, ...]:
            answers = []
            for move in suffix:
                at = _follow(table, (move,), at)
                answers.append(outputs[at])
            return tuple(answers)

        # The inner paths already try every single input. Longer witnesses can
        # distinguish several pairs along the way since we check every prefix.
        choices = dict.fromkeys([*((a,) for a in self.tree.alphabet), *witnesses])
        traces = {s: [trace(i, s) for i in range(len(outputs))] for s in choices if s}
        identifiers: list[list[Word]] = []
        for i, output in enumerate(outputs):
            chosen: list[Word] = [()]
            others = {j for j, other in enumerate(outputs) if other == output and i != j}
            while others:
                # Prefer the most distinctions per step. Only coverage matters for correctness.
                splits = {s: {j for j in others if t[i] != t[j]} for s, t in traces.items()}
                best = max(splits, key=lambda s: (len(splits[s]) / len(s), len(splits[s])))
                if not splits[best]:
                    raise _NoAnswer(f"the table cannot distinguish row {i} from {min(others)}")
                chosen.append(best)
                others -= splits[best]
            identifiers.append(chosen)
        return identifiers

    def _suite(self, table: Table) -> Iterable[Word]:
        """Wp checks all witnesses through depth extra. Only the last step uses row identifiers."""
        suffixes = list(dict.fromkeys([(), *self._witnesses().values()]))
        identifiers = self._identifiers(table, suffixes)
        copies = self.tree.copies
        # Stop an oversized suite before even building its tree in memory.
        left = (copies.limit - copies.counts["machines"]) // (2 * copies.size * self.tree.repeats)
        needed: set[Word] = set()
        for at, access in enumerate(self.tree.basis):
            # Try inputs that visibly change this state first. A short
            # counterexample can save a long walk through the wrong table.
            first = sorted(
                self.tree.alphabet, key=lambda a: self.tree.seen[(*access, a)] == self.tree.seen[access]
            )
            for depth in range(self.extra + 2):
                for middle in itertools.product(first, repeat=depth):
                    tests = identifiers[_follow(table, middle, at)] if depth == self.extra + 1 else suffixes
                    for suffix in tests:
                        word = access + middle + suffix
                        if word in self.tree.seen or word in needed:
                            continue
                        needed.add(word)
                        if len(needed) > left:
                            raise _NoAnswer(f"the final test needs more than {copies.limit} machines in all")
                        yield word

    async def _refine(self, table: Table, word: Word) -> None:
        """Replace one more prefix by its access word until the answer changes.

        At that edge the remaining suffix separates a child from its proposed
        target. This permanently rules out at least one candidate.
        """
        basis = list(self.tree.basis)
        wrong = self.tree.seen[word]
        at = 0
        for i, move in enumerate(word):
            at = _follow(table, (move,), at)
            shorter = basis[at] + word[i + 1 :]
            await self.tree.ask([shorter])
            if self.tree.seen[shorter] != wrong:
                return
        raise _NoAnswer(f"could not explain the difference at {_way(word)}")

    async def _test(self, table: Table) -> Word | None:
        outputs = [self.tree.seen[b] for b in self.tree.basis]

        def mismatch(word: Word) -> bool:
            return self.tree.seen[word] != outputs[_follow(table, word)]

        # An older observation may already disprove this table.
        for word in self.tree.seen:
            if mismatch(word):
                return word
        return await self.tree.ask(self._suite(table), mismatch)

    async def run(self) -> tuple[Table, Witnesses]:
        await self.tree.start()
        while True:
            table = await self._close()
            wrong = await self._test(table)
            if wrong is None:
                walk_forwards(table.positions)
                work_backwards(table.positions)
                return table, self._witnesses()
            self.tree.copies.counts["counterexamples"] += 1
            await self._refine(table, wrong)


async def learn(
    engine: Engine,
    incident: Incident,
    *,
    extra: int = 1,
    repeats: int = 2,
    rooms: int = 8,
    max_states: int = 40,
    max_machines: int = 20000,
    seed: int = 0,
) -> Learned:
    """Learn from one armed point. A failed test leaves no actionable verdicts."""
    start = time.monotonic()
    counts: dict[str, Any] = dict.fromkeys(
        ("steps", "machines", "repeated", "conflicts", "failed", "points_kept_at_most", "counterexamples"), 0
    )
    counts.update(extra=extra, repeats=repeats, certified=False, why_not=[])
    copies = _Copies(engine, incident, max(1, rooms), max_machines, counts)
    alphabet = [*incident.moves, CUT]
    if seed:
        random.Random(seed).shuffle(alphabet)
    tree = _Tree(copies, max(1, repeats), rooms, tuple(alphabet))
    try:
        try:
            if incident.probe is not None:
                raise _NoAnswer("the learner cannot use a probe")
            if extra < 0 or repeats < 2 or min(rooms, max_states, max_machines) < 1:
                raise _NoAnswer("need extra >= 0, at least two repeats and positive limits")
            table, witnesses = await _Learner(tree, extra, max_states).run()
        finally:
            await to_the_end(copies.clean())
    except (_NoAnswer, EngineError) as error:
        if isinstance(error, _Changed):
            counts["conflicts"] += 1
            counts["traces"] = tree.traces(error.word, (error.saved, None), (error.seen, None))
        counts["why_not"].append(str(error))
        positions = [
            Position(i, json.loads(tree.seen[b][0]), len(b), open_because=str(error), cut_short=True)
            for i, b in enumerate(tree.basis)
            if b in tree.seen
        ]
        table = Table(
            incident.name,
            list(incident.moves),
            positions or [Position(0, {}, 0, open_because=str(error), cut_short=True)],
        )
        witnesses = {}
    else:
        counts["certified"] = True
    table.machines = counts["machines"]
    counts.update(
        states=len(tree.basis),
        sequences=len(tree.seen),
        steps_saved=max(0, repeats * sum(map(len, tree.seen)) - counts["steps"]),
        seconds=round(time.monotonic() - start, 3),
    )
    counts["condition"] = (
        "The tests passed. The table gives the right answers for every sequence of listed commands "
        "and power cuts if copies behave like the original, the machine is deterministic and it has "
        f"at most {len(tree.basis) + extra} distinguishable states "
        f"({len(tree.basis)} found plus {extra} assumed). Testing cannot prove these assumptions."
        if counts["certified"]
        else "No answer. Do not use this table for verdicts."
    )
    return Learned(table, witnesses, dict(enumerate(tree.basis)), counts)


def compare(table: Table, full: Table) -> dict[str, int]:
    """Visit all pairs reached by the same sequence, even when one table merged states.

    The full table tries nothing from a state that its author calls beyond repair. There we can compare
    only that claim: the learned table, which went on, must have found no way out either.
    """
    if set(table.moves) != set(full.moves):
        raise ValueError("the two tables list different commands")
    # Break ties between equally short repairs in the same order.
    full = replace(full, moves=table.moves)
    counts = dict.fromkeys(
        (
            "verdicts_agree",
            "verdicts_differ",
            "shortest_agree",
            "shortest_differ",
            "lost_agree",
            "lost_differ",
            "same_future",
        ),
        0,
    )
    pending = deque([(0, 0)])
    seen = set(pending)
    while pending:
        i, j = pending.popleft()
        left, right = table.positions[i], full.positions[j]
        if any(p.open_because or p.cut_short or p.passes is None for p in (left, right)):
            raise ValueError("cannot compare an open position")
        if right.lost_because and not right.after:
            counts["lost_agree" if left.proven_lost else "lost_differ"] += 1
            continue
        for a, b in zip(check.verdicts(table, i), check.verdicts(full, j), strict=True):
            if a[1] == b[1]:
                counts["verdicts_agree"] += 1
                continue
            # The full description can show a change that no command ever turns into another result.
            # Then it says WIN KEPT where the learner says NO EFFECT, and both lead to the same future.
            there = table.positions[left.after[a[0]]], full.positions[right.after[b[0]]]
            same = a[1] == "NO EFFECT" and there[0].wins_in == there[1].wins_in
            counts["same_future" if same and b[1] != "DANGER" else "verdicts_differ"] += 1
        same = left.wins_in == right.wins_in and check.shortest(table, i) == check.shortest(full, j)
        counts["shortest_agree" if same else "shortest_differ"] += 1
        for move in (*table.moves, CUT):
            a = left.after_cut if move is CUT else left.after.get(move)
            b = right.after_cut if move is CUT else right.after.get(move)
            if a is None or b is None:
                raise ValueError("the comparison needs both tables to follow every command and cut")
            if (a, b) not in seen:
                seen.add((a, b))
                pending.append((a, b))
    return counts


def _differences(result: Learned, names: dict[str, str]) -> Iterable[str]:
    table = result.table
    for (i, j), word in result.witnesses.items():
        if json.dumps(table.positions[i].state, sort_keys=True) != json.dumps(
            table.positions[j].state, sort_keys=True
        ):
            continue
        left, right = (table.positions[_follow(table, word, at)] for at in (i, j))
        ways = " and ".join(f"{at} ({_way(result.access[at], names)})" for at in (i, j))
        start = f"{ways}: These two look the same."
        if not word:
            yield f"{start} Only position {i if left.passes else j} passes the check."
            continue
        if left.passes != right.passes:
            why = f"only the copy from position {i if left.passes else j} passes"
        else:
            why = f"one shows {json.dumps(left.state)} and the other shows {json.dumps(right.state)}"
        yield f"{start} {_way(word, names)} tells them apart: after it, {why}."


def _report(result: Learned, names: dict[str, str]) -> int:
    cert = result.certificate
    print(
        f"{result.table.name}: {cert['states']} states, {cert['sequences']} sequences, "
        f"{cert['machines']} machines"
    )
    if comparison := cert.get("comparison"):
        for key in ("verdicts", "shortest"):
            print(f"{key}: {comparison[key + '_agree']} agree, {comparison[key + '_differ']} differ")
        if comparison["same_future"]:
            print(
                f"NO EFFECT here, a change without consequence in the full description: "
                f"{comparison['same_future']}"
            )
        if stopped := comparison["lost_agree"] + comparison["lost_differ"]:
            print(
                f"called beyond repair by the full description: {stopped}. "
                f"The learner tried on and found no way out of {comparison['lost_agree']}"
            )
    if not cert["certified"]:
        print("No certified answer.")
        for why in cert["why_not"]:
            print(why)
        return 2
    print(cert["condition"])
    rows = check.verdicts(result.table)
    for move, verdict, reason in rows:
        if verdict == "NO EFFECT":
            reason = "no sequence we tried can tell it from the state before"
        print(f"  {verdict:10}{names.get(move, move)}  {reason}")
    if way := check.shortest(result.table):
        print(f"Shortest way out: {_way(tuple(way), names)}.")
    for line in _differences(result, names):
        print(line)
    return int(any(verdict == "DANGER" for _, verdict, _ in rows))


def _incident(said: dict[str, Any], see: str) -> Incident:
    broken = check.incident(said)
    if see == "state":
        return broken

    async def nothing(room: Room) -> State:
        # Keep the same wait for a quiet machine, even when the description is hidden.
        await broken.state(room)
        return {}

    # A probe only adds to the description, so it is hidden with it.
    return replace(broken, state=nothing, probe=None)


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("file", type=Path)
    parser.add_argument("--extra", type=int, default=1)
    parser.add_argument("--see", choices=("nothing", "state"), default="state")
    parser.add_argument("--rooms", type=int, default=8)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--compare", type=Path)
    parser.add_argument("--image", default=os.environ.get("ROOM_IMAGE"))
    parser.add_argument("--memory", type=int, default=512, help="MiB per machine")
    parser.add_argument("--cpus", type=int, default=1)
    parser.add_argument("--max-machines", type=int, default=20000)
    parser.add_argument("--max-states", type=int, default=40)
    parser.add_argument("--repeats", type=int, default=2)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    try:
        said = check.read(args.file.read_text())
        if args.image:
            said["image"] = args.image
        if not said.get("image"):
            raise ValueError("give an image in the incident file, ROOM_IMAGE or --image")
        incident = _incident(said, args.see)
        full = Table.from_dict(json.loads(args.compare.read_text())) if args.compare else None
        from .engine.virtax import Shape, VirtaxEngine

        login = (os.environ["ROOM_USER"], os.environ["ROOM_TOKEN"]) if "ROOM_TOKEN" in os.environ else None
        engine = VirtaxEngine(
            Shape(memory=args.memory << 20, cpus=args.cpus),
            at_once=args.rooms,
            credentials=login,
            same_name=said.get("same_name", False),
        )
        await engine.reach()
        try:
            check._end_politely()
            if said.get("machines"):
                from .engine.group import GroupEngine

                engine = GroupEngine(engine, said["machines"], at_once=args.rooms)
            result = await learn(
                engine,
                incident,
                extra=args.extra,
                repeats=args.repeats,
                rooms=args.rooms,
                max_states=args.max_states,
                max_machines=args.max_machines,
                seed=args.seed,
            )
        finally:
            left = await check.swept(engine)
        cert = result.certificate
        if left:
            cert["why_not"].append(str(left))
        if full and cert["certified"]:
            try:
                counts = cert["comparison"] = compare(result.table, full)
                if counts["verdicts_differ"] or counts["shortest_differ"] or counts["lost_differ"]:
                    cert["why_not"].append("the table differs from the full description")
            except ValueError as error:
                cert["why_not"].append(str(error))
        if cert["why_not"] and cert["certified"]:
            cert["certified"] = False
            cert["condition"] = "No answer. Do not use this table for verdicts."
            # Keep the observed edges for replay, but withdraw the saved answers too.
            for row in result.table.positions:
                row.refused = row.cut_short = True
                row.open_because = "; ".join(cert["why_not"])
                row.wins_in = None
                row.proven_lost = False
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(json.dumps(result.to_dict()) + "\n")
        return _report(result, said["names"])
    except (OSError, ValueError, EngineError, ModuleNotFoundError) as error:
        print(f"No certified answer: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    check.started(main)
