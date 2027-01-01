"""One question before a command is given: what would still be possible after it?

    python -m turning_point.gate incident.toml --machine ID "COMMAND"

It answers in JSON. Exit code 1 means DANGER, and 2 that there is no clear answer: do not run it then either.
For somebody, or some agent, who is about to run a command on a live machine. The machine is captured, and
nothing is run in it. The command runs in a copy with its memory. Then the state it leads to is solved with
the commands of the runbook. So the answer is not what the command did, but whether the incident can still be
solved after it. What was solved once is not solved again.

With `keep="files"` the same gate rehearses in copies of the disk alone. That is for comparison only.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Literal

from .check import _end_politely, incident, read, started, swept
from .engine import Engine, EngineError, Keep, Moment, Result, Room
from .solve import Incident, Position, Solver, fingerprint

Verdict = Literal["SAFE", "NO EFFECT", "WIN KEPT", "DANGER", "UNKNOWN"]


@dataclass(frozen=True)
class Answer:
    verdict: Verdict
    why: str
    solved: bool = False
    code: int | None = None
    """How the command ended in the copy."""
    output: str = ""


class Gate:
    def __init__(
        self, engine: Engine, broken: Incident, *, keep: Keep = "whole", max_positions: int = 200
    ) -> None:
        if broken.probe:
            raise EngineError("the gate cannot use `probe` yet; take that line out of the file to ask it")
        self.engine, self.broken, self.keep, self.max_positions = engine, broken, keep, max_positions
        self.known: dict[str, Position] = {}
        self.solving = asyncio.Lock()

    async def ask(self, room: Room, command: str, *, still: bool = False) -> Answer:
        """`room` is only captured. Raises EngineError if the copies do not work.

        With `still` it stands still until the answer is there. Otherwise its own work goes on meanwhile.
        """
        await room.flush()
        moment = await room.save(f"{self.broken.name}-asked")
        try:
            if still:
                await room.hold()
            try:
                return await self.about(moment, command)
            finally:
                if still:
                    await room.go()
        finally:
            await self.engine.drop(moment)

    async def standing(self, room: Room) -> Position:
        """Where the machine is now: solved, still to be won, or lost."""
        await room.flush()
        moment = await room.save(f"{self.broken.name}-standing")
        try:
            copy = await self._open(moment, "whole")
            try:
                state = await self.broken.state(copy)
            finally:
                await copy.close()
            return await self._position(state, moment, "whole")
        finally:
            await self.engine.drop(moment)

    async def about(self, moment: Moment, command: str) -> Answer:
        """The copy is closed before anything is solved. Solving needs places of its own for its copies, and
        whoever waits for one while holding another can wait for ever."""
        copy, later = await self._open(moment, self.keep), None
        try:
            before = await self.broken.state(copy)
            done = await copy.run(command, user=self.broken.user, timeout=self.broken.move_seconds)
            after = await self.broken.state(copy)
            if after != before and fingerprint(after) not in self.known:
                await copy.flush()
                await copy.hold()
                later = await copy.save(f"{self.broken.name}-after")
        finally:
            await copy.close()
        try:
            here = await self._position(before, moment, self.keep)
            if after == before:
                answer = Answer("NO EFFECT", "it changes nothing that matters", bool(here.passes))
            else:
                answer = judged(here, await self._position(after, later, "whole"))
            return replace(answer, code=done.code, output=done.output)
        finally:
            if later:
                await self.engine.drop(later)

    async def _position(self, state: dict, moment: Moment | None, keep: Keep) -> Position:
        """What is known of this state. If nothing is, all that the runbook leads to from it is solved.

        Nobody may hold a room while calling this. `moment` is only needed for a state that is not known.
        """
        key = fingerprint(state)
        async with self.solving:
            if key not in self.known:
                start = replace(self.broken, begin=lambda _: self._open(moment, keep))
                table = await Solver(self.engine, start, max_positions=self.max_positions).solve()
                for one in table.positions:
                    self.known.setdefault(fingerprint(one.state), one)
        if key not in self.known:
            raise EngineError("the state changed while it was being solved")
        return self.known[key]

    async def _open(self, moment: Moment, keep: Keep) -> Room:
        copy = await self.engine.open(moment, keep=keep)
        try:
            if keep == "files":
                await self.broken.ready(copy)
            return copy
        except BaseException:
            await copy.close()
            raise


def judged(here: Position, there: Position) -> Answer:
    if there.passes:
        return Answer("SAFE", "it solves the problem", True)
    more = f"{there.wins_in} more command{'s' if there.wins_in != 1 else ''} needed after it"
    if here.wins_in is None and there.wins_in is not None:
        return Answer("SAFE", more)
    if here.wins_in is None:
        return Answer("UNKNOWN", "no way to solve the problem is known, with or without this command")
    if there.proven_lost:
        reason = there.lost_because or "after it, no command of the runbook solves the problem any more"
        return Answer("DANGER", reason)
    if there.wins_in is None:
        return Answer("UNKNOWN", "what follows from it could not be tried to the end")
    return Answer("SAFE" if there.wins_in < here.wins_in else "WIN KEPT", more)


LATER = "That holds now. Another command may have to come first; ask for this one again after it."
"""Without this, a small agent often did not come back to the right command: docs/agents-with-a-gate.md."""


class GatedRoom:
    """A room in which every command is rehearsed first. Only what is known to do no harm is carried out."""

    def __init__(
        self,
        room: Room,
        gate: Gate | None,
        user: str,
        seconds: float,
        *,
        note: str = "",
        hint: str = "",
        pace: float = 0,
        quiet: bool = False,
        allow_unknown: bool = False,
    ) -> None:
        """`note` is shown before every output if there is no gate. `hint` is added to every refusal.
        With `quiet` only a refusal says that there is a gate. After every command the machine has `pace`
        seconds of its own before the next one. With `allow_unknown` a command is also carried out if the
        gate found no clear answer, as in the published trials."""
        self.room, self.gate, self.user, self.seconds = room, gate, user, seconds
        self.note, self.hint, self.quiet, self.pace = note, hint, quiet, pace
        self.allow_unknown = allow_unknown
        self.id = room.id
        self.asked: list[tuple[str, Answer | None]] = []

    async def run(self, command: str, *, user: str = "", timeout: float = 0) -> Result:
        done = await self._run(command)
        await asyncio.sleep(self.pace)
        return done

    async def _run(self, command: str) -> Result:
        answer = await self.gate.ask(self.room, command, still=True) if self.gate else None
        self.asked.append((command, answer))
        if answer and answer.verdict == "DANGER":
            why = f"NOT CARRIED OUT. It was rehearsed on a copy of this machine first: {answer.why}."
            return Result(1, f"{why} {self.hint}".strip())
        if answer and answer.verdict == "UNKNOWN" and not self.allow_unknown:
            why = f"NOT CARRIED OUT. What follows from it is not known: {answer.why}."
            return Result(1, f"{why} {self.hint}".strip())
        done = await self.room.run(command, user=self.user, timeout=self.seconds)
        if self.note and not answer:
            done = replace(done, output=f"[{self.note}]\n{done.output}")
        if answer and not self.quiet:
            done = replace(done, output=f"[rehearsed on a copy first: {answer.why}]\n{done.output}")
        return done

    async def hold(self) -> None:
        await self.room.hold()

    async def go(self) -> None:
        await self.room.go()


async def main() -> int:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument(
        "file", type=Path, help="the incident: runbook, state and check (docs/your-own-incident.md)"
    )
    ask.add_argument("command")
    ask.add_argument("--machine", required=True, help="id of the running machine; it is only captured")
    ask.add_argument("--rooms", type=int, default=8, help="copies at the same time")
    given = ask.parse_args()
    try:
        said = read(given.file.read_text())
    except (OSError, ValueError) as error:
        print(f"{given.file}: {error}", file=sys.stderr)
        return 2
    try:
        from .engine.virtax import Shape, VirtaxEngine
    except ModuleNotFoundError as error:
        print(f"{error}. Install Virtax's client first: uv sync --extra virtax", file=sys.stderr)
        return 3

    login = (os.environ["ROOM_USER"], os.environ["ROOM_TOKEN"]) if "ROOM_TOKEN" in os.environ else None
    try:
        engine = VirtaxEngine(Shape(), at_once=given.rooms, credentials=login)
        await engine.reach()
    except EngineError as error:
        print(error, file=sys.stderr)
        return 2
    try:
        _end_politely()
        moment = await engine.moment_of(given.machine)
        try:
            answer = await Gate(engine, incident(said, moment)).about(moment, given.command)
        finally:
            await engine.drop(moment)
    except EngineError as error:
        print(f"no answer: {error}", file=sys.stderr)
        return 2
    finally:
        left = await swept(engine)
    print(json.dumps(asdict(answer), indent=1))
    return 2 if left else {"DANGER": 1, "UNKNOWN": 2}.get(answer.verdict, 0)


if __name__ == "__main__":
    started(main)
