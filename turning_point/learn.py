"""Learn which copies behave alike under the commands and the power cut.

The observation tree records the description and the grade at every prefix.
As in L# we keep one access word for each state we can tell apart. A shared
suffix with different observations is evidence that two words are apart.

The W-method test covers every sequence if the machine is deterministic under
these inputs and has at most `extra` more distinguishable states than we found.
Testing cannot establish that bound.
"""

from __future__ import annotations

import asyncio
import itertools
import json
import logging
import random
import time
from collections import deque
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from typing import Any, Self

from .engine import Engine, EngineError, Moment, Room
from .engine.base import to_the_end
from .solve import LOOKS, Incident, Position, State, Table, together, walk_forwards, work_backwards

CUT = None
Word = tuple[str | None, ...]
Observation = tuple[State, bool]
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


class _Copies:
    """Own all rooms and points, including ones made just as a task is cancelled."""

    def __init__(
        self, engine: Engine, incident: Incident, rooms: int, max_machines: int, counts: dict[str, Any]
    ) -> None:
        self.engine, self.incident = engine, incident
        self.places = asyncio.Semaphore(rooms)
        self.size = len(getattr(engine, "members", {})) or 1
        self.limit = max_machines
        self.counts = counts
        self.rooms: dict[str, Room] = {}
        self.points: dict[str, Moment] = {}

    async def _open(self, point: Moment | None, cut: bool) -> Room:
        if self.counts["machines"] + self.size > self.limit:
            raise _NoAnswer(f"the machine limit is {self.limit}")
        self.counts["machines"] += self.size
        if point is None:
            begin = self.incident.begin
            room = await (begin(self.engine) if begin else self.engine.start(self.incident.image))
        else:
            room = await self.engine.open(point, keep="files" if cut else "whole")
        self.rooms[room.id] = room
        return room

    async def _close(self, room: Room) -> None:
        await room.close()
        del self.rooms[room.id]

    async def _try[T](
        self, point: Moment | None, work: Callable[[Room], Awaitable[T]], what: str, *, cut: bool = False
    ) -> T:
        async with self.places:
            for attempt in range(3):
                try:
                    room = await to_the_end(self._open(point, cut))
                    try:
                        return await work(room)
                    finally:
                        await to_the_end(self._close(room))
                except (EngineError, TimeoutError) as error:
                    self.counts["failed"] += 1
                    why = f"{what}: {str(error) or type(error).__name__}"
                    logging.warning("%s", why)
                    if attempt == 2:
                        raise _NoAnswer(f"{why} (three attempts)") from error
        raise AssertionError("no attempt made")

    async def _save(self, room: Room) -> Moment:
        point = await room.save(f"{self.incident.name}-learn")
        self.points[point.id] = point
        self.counts["points_kept_at_most"] = max(self.counts["points_kept_at_most"], len(self.points))
        return point

    async def capture(self, word: Word, parent: Moment | None) -> tuple[State, Moment]:
        incident = self.incident
        cut = bool(word) and word[-1] is CUT

        async def move(room: Room) -> tuple[State, Moment]:
            if not word:
                if not incident.begin:
                    await incident.ready(room)
                    await incident.arm(room)
            else:
                self.counts["steps"] += 1
                if cut:
                    await incident.ready(room)
                else:
                    await room.run(word[-1], user=incident.user, timeout=incident.move_seconds)
            # As in Solver, the disk must be current before we can try a power cut.
            state = await incident.state(room)
            for _ in range(LOOKS):
                await room.flush()
                before, state = state, await incident.state(room)
                if before == state:
                    await room.hold()
                    return state, await to_the_end(self._save(room))
            raise EngineError("the state kept changing while files were written out")

        return await self._try(parent, move, f"trying {_way(word)}", cut=cut)

    async def grade(self, word: Word, point: Moment) -> bool:
        async def check(room: Room) -> bool:
            passed = await self.incident.passes(room)
            if not isinstance(passed, bool):
                raise EngineError("`passes` gave no answer")
            return passed

        return await self._try(point, check, f"grading after {_way(word)}")

    async def drop(self, points: Points) -> None:
        async def remove(point: Moment) -> None:
            await self.engine.drop(point)
            del self.points[point.id]

        await together(remove(point) for point in points)

    async def clean(self) -> None:
        for room in list(self.rooms.values()):
            await self._close(room)
        await self.drop(tuple(self.points.values()))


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
        prefix = [self.seen[word[:i]] for i in range(len(word))]
        counts["traces"] = [
            {
                "word": list(word),
                "observations": [{"state": s, "passes": g} for s, g in [*prefix, last]],
            }
            for last in (self.seen[word], result)
        ]
        raise _NoAnswer(f"independent copies disagreed at {_way(word)}: {json.dumps(counts['traces'])}")

    async def start(self) -> None:
        state, root = await self.copies.capture((), None)
        self.basis[()] = (root,) * self.repeats
        for grade in await together(self.copies.grade((), root) for _ in range(self.repeats)):
            self._record((), (state, grade))

    async def _step(self, word: Word, parents: Points) -> Points:
        async def one(parent: Moment) -> Moment:
            state, point = await self.copies.capture(word, parent)
            grade = await self.copies.grade(word, point)
            self._record(word, (state, grade))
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
                        Position(index[b], state, len(b), passed, after=after, after_cut=index[(*b, CUT)])
                    )
                return Table(self.incident.name, list(self.incident.moves), positions)

    def _witnesses(self) -> Witnesses:
        answers = {}
        for (i, a), (j, b) in itertools.combinations(enumerate(self.tree.basis), 2):
            suffix = self.tree.apart(a, b)
            assert suffix is not None
            answers[i, j] = suffix
        return answers

    def _suite(self) -> Iterable[Word]:
        """State cover, up to extra + 1 inputs, then every distinguishing suffix."""
        suffixes = dict.fromkeys([(), *self._witnesses().values()])
        copies = self.tree.copies
        # Stop an oversized suite before even building its tree in memory.
        left = (copies.limit - copies.counts["machines"]) // (2 * copies.size * self.tree.repeats)
        needed: set[Word] = set()
        for access in self.tree.basis:
            # Try inputs that visibly change this state first. A short
            # counterexample can save a long walk through the wrong table.
            first = sorted(
                self.tree.alphabet, key=lambda a: self.tree.seen[(*access, a)] == self.tree.seen[access]
            )
            for depth in range(self.extra + 2):
                for middle in itertools.product(first, repeat=depth):
                    for suffix in suffixes:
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

    async def run(self) -> tuple[Table, Witnesses]:
        await self.tree.start()
        while True:
            table = await self._close()

            def mismatch(word: Word, table: Table = table) -> bool:
                here = table.positions[_follow(table, word)]
                return self.tree.seen[word] != (here.state, here.passes)

            # An older observation may already disprove this table.
            wrong = next((w for w in self.tree.seen if mismatch(w)), None)
            if wrong is None:
                wrong = await self.tree.ask(self._suite(), mismatch)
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
        counts["why_not"].append(str(error))
        positions = [
            Position(i, tree.seen[b][0], len(b), open_because=str(error), cut_short=True)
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
    return Learned(table, witnesses, dict(enumerate(tree.basis)), counts)
