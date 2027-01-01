"""Is an incident file sound? Tried in Docker, without Virtax: `python -m turning_point.check FILE --docker`.

Docker cannot copy a running machine, so this gives no verdicts. It starts the machine again for every command
and looks for the mistakes that would spoil the answers: a machine that never becomes ready or does not come
back after a power cut, a state that shows a clock or a process number, breaking that changes nothing, a check
that passes on the broken machine, a command that does not exist.
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from functools import partial
from typing import Any, Protocol

from .check import incident
from .engine import EngineError, Result
from .solve import Incident, State

MOVE_LIMIT = 8  # Including the first try.
MISSING = {126: "cannot be executed", 127: "was not found"}


class CutRoom(Protocol):
    """A room that can also lose its power: the disk stays, the memory is gone."""

    async def run(self, command: str, *, user: str = "ops", timeout: float = 20) -> Result: ...
    async def cut(self) -> None: ...
    async def close(self) -> None: ...


@dataclass
class Trial:
    lines: list[str] = field(default_factory=list)
    """What was seen, in the order it was tried."""
    faults: list[str] = field(default_factory=list)
    """The file has to change: the answers would be wrong, or there would be none."""
    doubts: list[str] = field(default_factory=list)
    """Somebody who knows the service should look at this."""


def differing(one: State, other: State) -> str:
    """The entries that are not the same, with both values, short enough to read."""

    def short(value: Any) -> str:
        text = json.dumps(value, sort_keys=True, ensure_ascii=False)
        return text if len(text) <= 60 else f"{text[:57]}..."

    keys = sorted(key for key in one.keys() | other.keys() if one.get(key) != other.get(key))
    return "; ".join(f"{key}: {short(one.get(key))}, then {short(other.get(key))}" for key in keys)


def last_line(text: str) -> str:
    return text.strip().splitlines()[-1][-160:] if text.strip() else ""


async def trial(
    start: Callable[[], Awaitable[CutRoom]], given: Mapping[str, Any], say: Callable[[str], None] = print
) -> Trial:
    heard: list[str] = []
    broken, names, out = incident(given, heard=heard), given.get("names", {}), Trial()

    def saw(text: str) -> None:
        out.lines.append(text)
        say(text)

    async def fresh(*, arm: bool = True, cut: bool = False) -> CutRoom:
        room = await start()
        try:
            await _step("`ready`", broken.ready(room))
            if arm:
                await _step("`arm`", broken.arm(room))
            if cut:
                await room.cut()
                await _step("after a power cut, `ready`", broken.ready(room))
            return room
        except BaseException:
            await room.close()
            raise

    try:
        # On a machine of its own, because the check may change it.
        healthy = await fresh(arm=False)
        try:
            saw("The machine starts and becomes ready.")
            well = await broken.passes(healthy)
        finally:
            await healthy.close()

        healthy = await fresh(arm=False)
        try:
            before = await _step("`state` on the healthy machine", broken.state(healthy))
            await _step("`arm`", broken.arm(healthy))
            first = await _step("`state` on the broken machine", broken.state(healthy))
            if first == before:
                out.faults.append(
                    "Breaking it changes nothing that `state` shows: it leaves out what matters."
                )
            else:
                saw(f"Breaking it changes: {differing(before, first)}")
            if await broken.passes(healthy):
                out.faults.append(
                    "`passes` succeeds on the broken machine, so nothing would have to be solved."
                )
            elif not well:
                out.doubts.append(
                    "`passes` fails on the healthy machine too. Right only if work is still to be done."
                )
        finally:
            await healthy.close()

        room = await fresh()
        try:
            second = await _step("`state`", broken.state(room))
            if second != first:
                out.faults.append(
                    "Two machines broken in the same way show different states, so equal copies would "
                    f"not be recognised. Leave out clocks, process numbers and random names. "
                    f"{differing(first, second)}"
                )
            await room.cut()
            await _step("after a power cut, `ready`", broken.ready(room))
            after = await _step("after a power cut, `state`", broken.state(room))
            if after == first:
                saw("A power cut changes nothing. A copy of the disk alone would show the same machine.")
            else:
                saw(f"A power cut changes: {differing(first, after)}")
            if await broken.passes(room):
                saw("After a power cut it passes: a copy of the disk alone would show nothing wrong.")
        finally:
            await room.close()
        saw("Each command on a fresh broken machine:")
        solving, idle = await _moves(fresh, broken, names, first, out, saw)
        if len(idle) == len(broken.moves):
            out.faults.append("No command changes anything that `state` shows.")
        if not solving:
            out.doubts.append(
                "No single command solves it. Fine if it takes several. If not, look at `passes`."
                + (f" The last it printed: {last}" if (last := last_line("\n".join(heard))) else "")
            )
        if after != first:
            saw("Each command after a power cut, as on a copy of the disk alone:")
            there, _ = await _moves(partial(fresh, cut=True), broken, names, after, out, saw)
            if only := [names.get(move, move) for move in there if move not in solving]:
                saw(f"So a copy of the disk alone would mislead: there, {' or '.join(only)} solves it.")
    except EngineError as error:
        out.faults.append(str(error))
    return out


async def _moves(
    fresh: Callable[[], Awaitable[CutRoom]],
    broken: Incident,
    names: Mapping[str, str],
    first: State,
    out: Trial,
    saw: Callable[[str], None],
) -> tuple[list[str], list[str]]:
    """Give every command once, each to its own machine. Answers those that solve it, and the idle ones."""
    solving, idle = [], []
    for move in broken.moves:
        name, room = names.get(move, move), await fresh()
        try:
            done = await room.run(move, user=broken.user, timeout=broken.move_seconds)
            if done.code in MISSING:
                fault = f"{name}: the command {MISSING[done.code]}: {done.output.strip()[-120:]}"
                out.faults += [fault] if fault not in out.faults else []
                continue
            state = await _step(f"after {name}, `state`", broken.state(room))
            passed = await broken.passes(room)
            if passed:
                solving.append(move)
            elif state == first:
                idle.append(move)
            told = "changes nothing" if state == first else differing(first, state)
            told = f"solves it ({told})" if passed else told
            why = f", {last}" if (last := last_line(done.output)) else ""
            code = f" (exit code {done.code}{why})" if done.code else ""
            saw(f"  {name}{code}: {told}")
            if passed and state == first:
                out.faults.append(f"{name} solves it, but `state` shows no difference.")
            if state != first and await _keeps_changing(room, broken, move, first, state):
                doubt = (
                    f"{name}: {MOVE_LIMIT} tries in a row gave {MOVE_LIMIT} new states. "
                    "If this continues, the solver may reach its position limit. "
                    "Cap a count in `state` only if larger values make no difference."
                )
                if doubt not in out.doubts:
                    out.doubts.append(doubt)
        finally:
            await room.close()
    return solving, idle


async def _keeps_changing(room: CutRoom, broken: Incident, move: str, first: State, state: State) -> bool:
    """A changing prefix is a warning, since even a long migration may eventually stop."""
    seen = [first, state]
    for _ in range(MOVE_LIMIT - 1):
        if broken.beyond_repair(seen[-1]):
            return False
        await room.run(move, user=broken.user, timeout=broken.move_seconds)
        again = await _step("`state`, after a command was repeated,", broken.state(room))
        if again in seen:
            return False
        seen.append(again)
    return not broken.beyond_repair(seen[-1])


async def _step[T](what: str, doing: Awaitable[T]) -> T:
    try:
        return await doing
    except EngineError as error:
        raise EngineError(f"{what}: {error}") from error


def told(out: Trial) -> str:
    lines = [""]
    lines += [f"MISTAKE  {one}" for one in out.faults] + [f"CHECK    {one}" for one in out.doubts]
    if not out.faults:
        lines.append(
            "The description is sound as far as Docker can tell. Docker cannot copy a running machine:"
        )
        lines.append("which commands are safe, only the solver on Virtax can say.")
    return "\n".join(lines)
