"""Solve an incident completely, the way an endgame table solves a chess position.

From the armed machine every command is tried in a whole copy of its own. Copies that reach the same state are
one position. Every position is graded in a copy that is thrown away. Then we work backwards: a position is
won if it passes as it is, or if some command leads to a won position. No language model takes part.

A files-only copy is one more move in the same table: the power is cut. So for every position we know what is
right, and what somebody would believe who tried the commands in files-only copies.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import random
from collections import deque
from collections.abc import Awaitable, Callable, Coroutine, Iterable, Sequence
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

from .engine import Engine, EngineError, Moment, Room

log = logging.getLogger(__name__)

State = dict[str, Any]
Grade = tuple[bool, str]
"""Whether the check passed and the last line of a failed check, if any."""

Worth = Literal["right", "detour", "some lose", "loses", "unknown", "silent", "too early"]
"""What files-only advice does on the real machine: `Table.worth`."""

REPEATS = 3
"""How often the audit gives a command that seems to change nothing."""

LOOKS = 3
"""How often a machine may have changed while its files were written out, before we give up on it."""


@dataclass(frozen=True)
class Incident:
    """One broken machine, as the solver needs it."""

    name: str
    image: str
    moves: Sequence[str]
    arm: Callable[[Room], Awaitable[None]]
    ready: Callable[[Room], Awaitable[None]]
    state: Callable[[Room], Awaitable[State]]
    """Wait until nothing goes on by itself any more, then tell all that can still matter. Machines with equal
    states must act alike under every move."""
    beyond_repair: Callable[[State], str | None]
    passes: Callable[[Room], Awaitable[bool]]
    """May change the room: it only ever gets a copy."""
    user: str = "ops"
    """Who gives the commands."""
    move_seconds: float = 20
    """The longest one command may take. A command that waits is a move like any other."""
    begin: Callable[[Engine], Awaitable[Room]] | None = None
    """Another way to get the broken machine than starting `image` and arming it."""
    too_far: Callable[[State], str | None] = lambda state: None
    """Where to stop although commands could still help. Such a position is open, never lost."""
    probe: Callable[[Room], Awaitable[State]] | None = None
    """Extra observations that can change the room. Run only after saving what we will copy."""
    check: Callable[[Room], Awaitable[Grade]] | None = None
    """Like passes, with the output of this particular check. Several copies can be graded at once."""


@dataclass
class Position:
    id: int
    state: State
    depth: int
    """Fewest commands from the start, counting a power cut as one."""
    passes: bool | None = None
    lost_because: str | None = None
    """Beyond repair: no command can help, so none is tried."""
    after: dict[str, int] = field(default_factory=dict)
    after_cut: int | None = None
    needs_cut: bool = False
    """Only reached through a power cut."""
    open_because: str | None = None
    """Some outcomes are unknown or the audit found a disagreement."""
    cut_short: bool = False
    """Open because of a full table, a machine failure or an audit disagreement."""
    wins_in: int | None = None
    """Fewest commands to a position that passes."""
    proven_lost: bool = False
    """No sequence of the commands wins. Every way ends in a position that is beyond repair."""
    refused: bool = False
    """Keep the observed moves for replay, but they cannot prove anything after a failed comparison."""

    @property
    def trusted_moves(self) -> dict[str, int]:
        return {} if self.refused else self.after


@dataclass
class Table:
    name: str
    moves: list[str]
    positions: list[Position]
    machines: int = 0
    merged: int = 0
    audit: dict[str, int] = field(default_factory=dict)

    @property
    def complete(self) -> bool:
        """Every position is proven won or lost, apart from those we chose not to follow further. Nothing was
        cut short by a full table or a failing machine."""
        return all(
            not one.cut_short and (one.wins_in is not None or one.proven_lost or one.open_because)
            for one in self.positions
        )

    def audit_notes(self) -> list[str]:
        notes = [f"Audit at position {p.id}: {p.open_because}" for p in self.positions if p.refused]
        if not notes and self.audit.get("different"):
            return [
                "This table was made before the solver left disputed positions open. "
                "Its answers can still rely on them."
            ]
        return notes

    def good(self, at: int) -> dict[str, int]:
        """Commands that keep a win possible, with the number of commands then still needed."""
        after = self.positions[at].trusted_moves
        rest = {move: self.positions[to].wins_in for move, to in after.items()}
        return {move: count for move, count in rest.items() if count is not None}

    def best(self, at: int) -> list[str]:
        good = self.good(at)
        return [move for move in self.moves if move in good and good[move] == min(good.values())]

    def believed(self, at: int) -> list[str] | None:
        """The best commands according to files-only copies of this position. None: they see no way to win."""
        here = self.positions[at]
        return None if here.refused or here.after_cut is None else self.best(here.after_cut) or None

    def worth(self, at: int) -> Worth | None:
        """What the best commands according to files-only copies do here. Everything that counts asks this.

        A command loses only if the position it leads to is proven lost. If that position is open, or the
        command could not be tried, nobody knows. None: there is nothing to compare, because no files-only
        copy was made or no win is known here.
        """
        here = self.positions[at]
        if here.refused or here.after_cut is None or here.wins_in is None:
            return None
        cut = self.positions[here.after_cut]
        if cut.passes:
            return "right" if here.passes else "too early"
        told, good = self.best(cut.id), self.good(at)
        if not told:
            return "silent" if cut.proven_lost else "unknown"
        lost = [move for move in told if move in here.after and self.positions[here.after[move]].proven_lost]
        if lost:
            return "loses" if len(lost) == len(told) else "some lose"
        if any(move not in good for move in told):
            return "unknown"
        # Judged by the worst of the commands they call equally good.
        return "right" if max(good[move] for move in told) + 1 == here.wins_in else "detour"

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> Table:
        rest = {key: value for key, value in data.items() if key != "positions"}
        return cls(positions=[Position(**one) for one in data["positions"]], **rest)


async def together[T](jobs: Iterable[Coroutine[Any, Any, T]]) -> list[T]:
    """Like asyncio.gather, but nothing goes on after it: if one job fails, the others are ended first.

    Otherwise they would still work with a point or a room that the caller is about to remove.
    """
    tasks = [asyncio.ensure_future(one) for one in jobs]
    try:
        return await asyncio.gather(*tasks)
    finally:
        for one in tasks:
            one.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


def fingerprint(state: State) -> str:
    return hashlib.sha256(json.dumps(state, sort_keys=True).encode()).hexdigest()


def work_backwards(positions: Sequence[Position]) -> None:
    """Fill in what is won, starting from the positions that pass as they are, and what is proven lost."""
    before: dict[int, set[int]] = {}
    for one in positions:
        one.wins_in = 0 if one.passes else None
        for to in one.trusted_moves.values():
            before.setdefault(to, set()).add(one.id)
    line = deque(one.id for one in positions if one.passes)
    while line:
        to = line.popleft()
        for at in before.get(to, ()):
            if positions[at].wins_in is None:
                positions[at].wins_in = positions[to].wins_in + 1
                line.append(at)
    in_doubt = {one.id for one in positions if one.open_because and one.wins_in is None}
    line = deque(in_doubt)
    while line:
        for at in before.get(line.popleft(), ()):
            if at not in in_doubt and positions[at].wins_in is None:
                in_doubt.add(at)
                line.append(at)
    for one in positions:
        one.proven_lost = one.wins_in is None and one.id not in in_doubt


def walk_forwards(positions: Sequence[Position]) -> None:
    """Fill in how far each position is from the start, and which are only reached through a power cut.

    This is worked out from the finished table. While solving, copies run side by side, and a position can be
    met through a cut first and without one later.
    """
    for cuts in (True, False):
        far, line = {0: 0}, deque([0])
        while line:
            here = positions[line.popleft()]
            for to in (*here.after.values(), *([here.after_cut] if cuts else [])):
                if to is not None and to not in far:
                    far[to] = far[here.id] + 1
                    line.append(to)
        for one in positions:
            if cuts:
                one.depth = far.get(one.id, one.depth)
            else:
                one.needs_cut = one.id not in far


class Solver:
    def __init__(
        self, engine: Engine, incident: Incident, *, max_positions: int = 400, tries: int = 3
    ) -> None:
        self.engine, self.incident = engine, incident
        self.max_positions, self.tries = max_positions, tries
        self.table = Table(incident.name, list(incident.moves), [])
        self.known: dict[str, int] = {}
        self.moments: dict[int, Moment] = {}
        self.twins: list[tuple[int, int, str | None]] = []
        """(from, to, move): another way into a position that was already known. `None` is the power cut."""
        self.failures: dict[int, str] = {}
        self.arrivals = {0: "the start"}
        self.lock = asyncio.Lock()

    async def solve(self, *, audits: int = 0, seed: int = 0) -> Table:
        try:
            await self._start()
            line = [0]
            while line:
                found = await together(self._expand(at) for at in line)
                line = sorted({new for some in found for new in some})
            walk_forwards(self.table.positions)
            work_backwards(self.table.positions)
            await self._audit(audits, random.Random(seed))
            if audits:
                await self._check_lost()
                if self.table.audit["different"] or self.table.audit["repaired"]:
                    work_backwards(self.table.positions)
            return self.table
        finally:
            await asyncio.gather(*(self.engine.drop(one) for one in self.moments.values()))
            self.moments.clear()

    async def _start(self) -> None:
        begin = self.incident.begin
        room = await (begin(self.engine) if begin else self.engine.start(self.incident.image))
        self.table.machines += 1
        try:
            if not begin:
                await self.incident.ready(room)
                await self.incident.arm(room)
            await self._arrive(room, depth=0, by_cut=False)
        finally:
            await room.close()
        await self._judge(0)

    async def _expand(self, at: int) -> list[int]:
        """Try everything from one position. Answers the positions seen for the first time."""
        here = self.table.positions[at]
        if here.lost_because or here.open_because:
            return []
        new = await together(self._move(at, move) for move in (*self.table.moves, None))
        fresh = [one for one in new if one is not None]
        await together(self._judge(one) for one in fresh)
        return fresh

    async def _move(self, at: int, move: str | None) -> int | None:
        """Make one move in a copy. `None` is the power cut. Answers the new position, if it is one."""
        here = self.table.positions[at]
        for left in reversed(range(self.tries)):
            try:
                room = await self._open(self.moments[at], move)
                try:
                    to, new = await self._arrive(
                        room, depth=here.depth + 1, by_cut=here.needs_cut or move is None
                    )
                finally:
                    await room.close()
            except EngineError as error:
                log.warning("%s: position %d, %s: %s", self.incident.name, at, move or "power cut", error)
                if not left:
                    here.cut_short = True
                    if move is not None:  # no verdict on a command rests on the power cut
                        here.open_because = f"{move}: {error}"
                continue
            if to is None:
                here.open_because, here.cut_short = "the table is full", True
                return None
            if move is None:
                here.after_cut = to
            else:
                here.after[move] = to
            if new:
                self.arrivals[to] = f"{move or 'power cut'} from position {at}"
            else:
                self.table.merged += 1
                self.twins.append((at, to, move))
            return to if new else None
        return None

    async def _open(self, moment: Moment, move: str | None) -> Room:
        """A copy in which the move has been made."""
        room = await self.engine.open(moment, keep="whole" if move is not None else "files")
        self.table.machines += 1
        try:
            if move is None:
                await self.incident.ready(room)
            else:
                await room.run(move, user=self.incident.user, timeout=self.incident.move_seconds)
            return room
        except BaseException:
            await room.close()
            raise

    async def _arrive(self, room: Room, *, depth: int, by_cut: bool) -> tuple[int | None, bool]:
        """Which position is this room in? A new one is saved, so that it can be copied in its turn."""
        state = await self.incident.state(room)
        if not self.incident.probe and (known := self.known.get(fingerprint(state))) is not None:
            return known, False
        state = await self._still(room, state)
        saved = await self._capture(room, state) if self.incident.probe else None
        try:
            at, new = await self._remember(room, state, saved, depth, by_cut)
            if new:
                saved = None  # kept in self.moments
            return at, new
        finally:
            if saved:
                await self.engine.drop(saved)

    async def _capture(self, room: Room, state: State) -> Moment:
        """The saved point never sees the probe. The room that runs it is about to be thrown away."""
        point = await room.save(f"{self.incident.name}-copy")
        try:
            if self.incident.probe:
                await room.go()
                state["probe"] = await self.incident.probe(room)
            return point
        except BaseException:
            await self.engine.drop(point)
            raise

    async def _remember(
        self, room: Room, state: State, saved: Moment | None, depth: int, by_cut: bool
    ) -> tuple[int | None, bool]:
        key = fingerprint(state)
        # Others are waited for only now, when the room stands still.
        async with self.lock:
            if key in self.known:
                return self.known[key], False
            if len(self.table.positions) >= self.max_positions:
                return None, False
            one = Position(len(self.table.positions), state, depth, needs_cut=by_cut)
            one.lost_because = self.incident.beyond_repair(state) or None
            if not one.lost_because:
                one.open_because = self.incident.too_far(state)
            self.moments[one.id] = saved or await room.save(f"{self.incident.name}-{one.id}")
            self.known[key] = one.id
            self.table.positions.append(one)
            return one.id, True

    async def _still(self, room: Room, state: State) -> State:
        """Stop a room, and tell the state it stands in. `state` is what it was a moment ago.

        Its own work may go on while files are written out. So we look again after that, and begin anew if
        something has changed. Every look waits until the machine has settled, within its own time limit.
        """
        for _ in range(LOOKS):
            await room.flush()
            before, state = state, await self.incident.state(room)
            if state == before:
                await room.hold()
                return state
        raise EngineError(f"the state kept changing while files were written out, {LOOKS} times in a row")

    async def _check(self, room: Room) -> Grade:
        if self.incident.check:
            return await self.incident.check(room)
        return await self.incident.passes(room), ""

    async def _grade(self, moment: Moment) -> Grade:
        """In a copy that is thrown away."""
        room = await self.engine.open(moment)
        self.table.machines += 1
        try:
            return await self._check(room)
        finally:
            await room.close()

    async def _judge(self, at: int) -> None:
        for left in reversed(range(self.tries)):
            try:
                self.table.positions[at].passes, self.failures[at] = await self._grade(self.moments[at])
                return
            except EngineError as error:
                log.warning("%s: grading position %d: %s", self.incident.name, at, error)
                if not left:
                    here = self.table.positions[at]
                    here.open_because, here.cut_short = f"grading: {error}", True

    def _refuse(self, here: Position, why: str) -> None:
        log.warning("%s: audit at position %d: %s", self.incident.name, here.id, why)
        if not here.refused:
            here.open_because = f"{here.open_because}. {why}" if here.open_because else why
            here.refused = here.cut_short = True

    async def _audit(self, times: int, dice: random.Random) -> None:
        """Were we right to merge? Enter a position the other way, grade it, make every move, and compare.

        The state we compare is our own description. If it left out something that matters, two ways into one
        position would sooner or later act differently here, or be graded differently at once. The power cut
        is compared like any other move. Half of the ways we enter by are power cuts, because what files-only
        copies advise rests on those.

        A command that seems to change nothing at the start is also given `REPEATS` times in one copy. It may
        count its tries where our description does not look. It is graded after that, too.
        """
        followed = {one.id for one in self.table.positions if not (one.lost_because or one.open_because)}
        ways = [one for one in self.twins if one[1] in followed]
        cuts = [one for one in ways if one[2] is None]
        commands = [one for one in ways if one[2] is not None]
        by_cut = min(len(cuts), max(times // 2, times - len(commands)))
        dice.shuffle(cuts)
        cuts.sort(key=lambda one: one[0] != 0)  # what files-only copies say at the start is always checked
        chosen = cuts[:by_cut] + dice.sample(commands, min(times - by_cut, len(commands)))
        # Use any remaining checks for grades at positions we stopped at.
        stopped = [one for one in self.twins if one[1] not in followed]
        chosen += dice.sample(stopped, min(times - len(chosen), len(stopped)))
        names = ("merges_checked", "cut_merges_checked", "grades_compared")
        names += ("moves_compared", "cuts_compared", "repeats_checked")
        report = dict.fromkeys((*names, "different", "failed"), 0)
        disputed = set()

        def place(at: int | None) -> str:
            return f"position {at}" if at is not None else "a state outside the table"

        def compare(there: Position, way: str, arrived: int | None, result: Grade) -> None:
            passes, last = result
            if arrived == there.id and there.passes in (None, passes):
                return
            report["different"] += 1

            def grade(passed: bool | None, line: str) -> str:
                if passed is None:
                    return "was not graded."
                if passed:
                    return "passes."
                return f"fails. The last it printed: {line}" if line else "fails."

            self._refuse(
                there,
                f"First ({self.arrivals[there.id]}), {place(there.id)} "
                f"{grade(there.passes, self.failures.get(there.id, ''))} "
                f"On replay ({way}), {place(arrived)} {grade(passes, last)}",
            )
            if passes != there.passes:
                disputed.add(there.id)

        for at, to, move in chosen:
            there = self.table.positions[to]
            moves: list[str | None] = list(there.after)
            if there.after_cut is not None:
                moves.append(None)
            try:
                room = await self._open(self.moments[at], move)
                try:
                    state = await self._still(room, await self.incident.state(room))
                    twin = await self._capture(room, state)
                finally:
                    await room.close()
                try:
                    jobs = [self._peek(twin, one) for one in moves]
                    result, *seen = await together([self._grade(twin), *jobs])
                finally:
                    await self.engine.drop(twin)
            except EngineError as error:
                log.warning("%s: audit: %s", self.incident.name, error)
                report["failed"] += 1
                continue
            report["merges_checked"] += 1
            report["cut_merges_checked"] += move is None
            report["grades_compared"] += 1
            way = f"{move or 'power cut'} from position {at}"
            compare(there, way, self.known.get(fingerprint(state)), result)
            report["cuts_compared"] += there.after_cut is not None
            for one, got in zip(moves, seen, strict=True):
                wanted = there.after_cut if one is None else there.after[one]
                report["moves_compared"] += 1
                if got != wanted:
                    report["different"] += 1
                    command = one or "power cut"
                    self._refuse(
                        there,
                        f"First ({self.arrivals[to]}), {command} led to {place(wanted)}. "
                        f"On replay ({way}), {command} led to {place(got)}.",
                    )
        idle = [move for move, to in self.table.positions[0].after.items() if to == 0] if times else []
        repeated = await together(self._again(move) for move in idle)
        for move, result in zip(idle, repeated, strict=True):
            report["failed" if result is None else "repeats_checked"] += 1
            if result is not None:
                compare(self.table.positions[0], f"{move} {REPEATS} times", *result)
        # Compare every replay with the original grade, even after the first disagreement.
        for at in disputed:
            self.table.positions[at].passes = None
        self.table.audit = report

    async def _again(self, move: str) -> tuple[int | None, Grade] | None:
        """Where does a seemingly idle command lead after REPEATS tries, and does it pass?"""
        try:
            room = await self._open(self.moments[0], move)
            try:
                for _ in range(REPEATS - 1):
                    await room.run(move, user=self.incident.user, timeout=self.incident.move_seconds)
                state = await self.incident.state(room)
                if self.incident.probe:
                    state = await self._still(room, state)
                    saved = await self._capture(room, state)
                else:
                    saved = None
                    result = await self._check(room)
            finally:
                await room.close()
            if saved:
                try:
                    result = await self._grade(saved)
                finally:
                    await self.engine.drop(saved)
            return self.known.get(fingerprint(state)), result
        except EngineError as error:
            log.warning("%s: %s, again: %s", self.incident.name, move, error)
            return None

    async def _check_lost(self) -> None:
        """Is lost really lost? `beyond_repair` is our own rule, so try every move from every lost position.

        The rule must still hold for each result. That tests it one command deep. A longer way back is ruled
        out by the rule alone, which only names facts that no command can undo.
        """
        lost = [one for one in self.table.positions if one.lost_because and one.id in self.moments]
        report = {"lost_checked": len(lost), "moves_from_lost": 0, "repaired": 0}

        async def still_lost(at: int, move: str) -> bool | None:
            for left in reversed(range(self.tries)):
                try:
                    room = await self._open(self.moments[at], move)
                    try:
                        state = await self.incident.state(room)
                        if self.incident.probe:
                            await room.go()
                            state["probe"] = await self.incident.probe(room)
                        return bool(self.incident.beyond_repair(state))
                    finally:
                        await room.close()
                except EngineError as error:
                    log.warning(
                        "%s: lost position %d, %s: %s%s",
                        *(self.incident.name, at, move, error, "" if left else ". Given up"),
                    )
            return None

        jobs = [(one.id, move) for one in lost for move in self.table.moves]
        answers = await together(still_lost(*job) for job in jobs)
        for (at, move), answer in zip(jobs, answers, strict=True):
            report["moves_from_lost"] += answer is not None
            report["repaired"] += answer is False
            self.table.audit["failed"] += answer is None
            if answer is False:
                self._refuse(self.table.positions[at], f"After {move}, the rule for a loss no longer held.")
        for one in lost:
            if one.passes:
                report["repaired"] += 1
                self._refuse(one, "The rule says this position is lost, but it passes.")
            if one.refused:
                one.lost_because = None
        self.table.audit |= report

    async def _peek(self, moment: Moment, move: str | None) -> int | None:
        room = await self._open(moment, move)
        try:
            state = await self.incident.state(room)
            if fingerprint(state) not in self.known:
                # Look as the solver looked: nothing is new until it stands still.
                state = await self._still(room, state)
            if self.incident.probe:
                await room.go()
                state["probe"] = await self.incident.probe(room)
            if (at := self.known.get(fingerprint(state))) is None:
                log.warning("%s: audit: a state never seen before: %s", self.incident.name, state)
            return at
        finally:
            await room.close()


@dataclass
class Findings:
    """What files-only copies would have made of the positions where a command is still needed."""

    positions: int = 0
    won: int = 0
    lost: int = 0
    decisions: int = 0
    """Positions reached without a power cut that can be won, but not by stopping now."""
    files_right: int = 0
    """All they call best is among the best."""
    files_detour: int = 0
    """The win stays possible, but takes more commands than it had to."""
    extra_commands: int = 0
    files_split: int = 0
    """Some of the commands they call best are proven to lose, but not all."""
    files_wrong: int = 0
    """Every command they call best is proven to throw the win away."""
    files_unknown: int = 0
    """None of them is proven to lose, but one leads to an open position, or could not be tried."""
    files_silent: int = 0
    """They see no way to win where there is one."""
    files_say_stop: int = 0
    """They show the problem as solved. Often only because a reboot starts a stopped service again."""


def findings(tables: Iterable[Table]) -> Findings:
    out = Findings()
    for table in tables:
        for one in table.positions:
            if one.needs_cut:
                continue
            out.positions += 1
            out.won += one.wins_in is not None
            out.lost += one.proven_lost
            if one.wins_in in (None, 0) or one.after_cut is None:
                continue
            out.decisions += 1
            worth = table.worth(one.id)
            out.files_right += worth == "right"
            out.files_detour += worth == "detour"
            out.files_split += worth == "some lose"
            out.files_wrong += worth == "loses"
            out.files_unknown += worth == "unknown"
            out.files_silent += worth == "silent"
            out.files_say_stop += worth == "too early"
            if worth == "detour":
                good = table.good(one.id)
                out.extra_commands += max(good[move] for move in table.believed(one.id)) + 1 - one.wins_in
    return out
