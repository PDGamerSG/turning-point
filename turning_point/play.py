"""Solve one incident and read the result, or open any position of it again as a real running machine.

python -m turning_point.play --family export_job --seed 1 --out runs/play
python -m turning_point.play --table runs/play/export_job-1.json
python -m turning_point.play --table runs/play/export_job-1.json --at 0 --then "svc status"

The second form needs no Virtax: it only prints a saved table. `--then` can be given more than once, and each
command gets a copy of its own. `@files` stands for what files-only copies recommend, `@best` for the best
command of the table.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import re
import sys
import time
from collections import Counter, deque
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from itertools import chain, repeat
from pathlib import Path
from typing import Any

from . import problems
from .engine import Engine, EngineError, Result, Room
from .solve import Incident, Solver, State, Table, Worth, findings, fingerprint, together, work_backwards
from .tasks import incident

Facts = dict[tuple[str, str], str]
"""(kind of thing, its name): what is true of it."""

POWER_CUT = "[power cut]"


# Reading a table. Nothing here touches a machine.


def load(path: Path) -> Table:
    """The verdicts are not taken from the file. They are worked out again from its moves and grades."""
    table = Table.from_dict(json.loads(path.read_text()))
    work_backwards(table.positions)
    return table


def plain(thing: Any) -> str:
    if isinstance(thing, Mapping):
        if "id" in thing:
            return str(thing["id"])
        words = {True: "{}", False: "not {}"}
        return ", ".join(
            words[value].format(key) if isinstance(value, bool) else f"{key} {plain(value)}"
            for key, value in thing.items()
            if value is not None
        )
    if isinstance(thing, list):
        words = [plain(one) for one in thing]
        return ", ".join(spans(words)) if all(map(str.isdigit, words)) else "; ".join(words)
    return str(thing)


def spans(names: Sequence[str]) -> list[str]:
    """Three or more numbers in a row as one: 7, 8, 9, 12 becomes 7-9, 12."""
    runs: list[list[str]] = []
    for name in names:
        if runs and name.isdigit() and runs[-1][-1].isdigit() and int(name) == int(runs[-1][-1]) + 1:
            runs[-1].append(name)
        else:
            runs.append([name])
    return [part for run in runs for part in ([f"{run[0]}-{run[-1]}"] if len(run) > 2 else run)]


def times(count: int) -> str:
    return {1: "once", 2: "twice"}.get(count, f"{count} times")


def facts(state: State) -> Facts:
    """A state as single facts, so that two states can be compared. Empty things are left out."""
    found: Facts = {}
    # Tables of `turning_point.check` hold whatever the user's own state command prints.
    ours = set(state) == {"services", "arrived", "rows"}
    for name, service in state["services"].items() if ours else ():
        found["service", name] = "running" if service["runs"] else "stopped"
        for part, value in service.items():
            if part != "runs" and value:
                found["memory of", f"{name} ({part})"] = plain(value)
    for thing in state["arrived"] if ours else ():
        key, often = ("partner received", str(thing["id"])), times(thing["times"])
        found[key] = f"{found[key]}, and {often} with other content" if key in found else often
    for name, rows in state["rows"].items() if ours else ():
        for row in rows:
            first, *_ = row
            rest = {key: value for key, value in row.items() if key != first}
            found[f"{name}:", str(row[first])] = plain(rest)
    for name, value in state.items() if not ours else ():
        found["", name] = plain(value)
    return found


def grouped(found: Facts) -> list[str]:
    """One line per kind and value: "service claims, postgres: running"."""
    names: dict[tuple[str, str], list[str]] = {}
    for (kind, name), value in found.items():
        names.setdefault((kind, value), []).append(name)
    return [f"{kind} {', '.join(spans(some))}: {value}".strip() for (kind, value), some in names.items()]


def changes(before: State, after: State) -> list[str]:
    """What is different afterwards, one line each. Empty: nothing that can matter has changed."""
    old, new = facts(before), facts(after)
    lines = grouped({key: value for key, value in new.items() if old.get(key) != value})
    lines += [f"gone: {line}" for line in grouped({k: v for k, v in old.items() if k not in new})]
    return lines or ["contents of a record differ"] if before != after else []


def way(table: Table, at: int) -> list[tuple[str | None, int]]:
    """The fewest steps from the start: (command, where it leads). None is a power cut.

    A power cut is only used for a position that cannot be reached without one.
    """
    for cuts in (False, True):
        came: dict[int, tuple[int, str | None]] = {}
        line, seen = deque([0]), {0}
        while line:
            here = line.popleft()
            if here == at:
                steps = []
                while here:
                    before, move = came[here]
                    steps.append((move, here))
                    here = before
                return steps[::-1]
            one = table.positions[here]
            ways = [(one.after[move], move) for move in table.moves if move in one.after]
            if cuts and one.after_cut is not None:
                ways.append((one.after_cut, None))
            for to, move in ways:
                if to not in seen:
                    seen.add(to)
                    came[to] = here, move
                    line.append(to)
    raise ValueError(f"nothing leads to position {at}")


def written(steps: Iterable[tuple[str | None, int]]) -> str:
    return "; ".join(move or POWER_CUT for move, _ in steps) or "the start"


def verdict(table: Table, at: int) -> str:
    one = table.positions[at]
    if one.passes:
        return "SOLVED"
    if one.wins_in is not None:
        return f"won in {one.wins_in}"
    if one.proven_lost:
        why = one.lost_because or "every command was tried, and none leads to a position that can be won"
        return f"PROVEN LOST: {why}"
    return f"OPEN: {one.open_because or 'it only leads to positions that are lost or open'}"


@dataclass(frozen=True)
class Advice:
    """What somebody would do who tried every command in files-only copies of a position, and what it does."""

    worth: Worth
    commands: tuple[str, ...] = ()
    """Empty: stop here, or there is no advice."""


def advice(table: Table, at: int) -> Advice | None:
    """None where there is nothing to compare: no files-only copy was made, or the win is already gone."""
    worth = table.worth(at)
    return None if worth is None else Advice(worth, tuple(table.believed(at) or ()))


def leads(table: Table, at: int, moves: Iterable[str]) -> str:
    after = table.positions[at].after
    return " | ".join(f"{move} -> {after[move]}" if move in after else move for move in moves)


def advised(table: Table, at: int) -> str | None:
    given = advice(table, at)
    if given is None:
        return None
    if given.worth == "silent":
        return "no command wins. WRONG: here one does"
    if given.worth == "too early":
        return "solved, stop here. TOO EARLY: this machine does not pass yet"
    if not given.commands and given.worth == "unknown":
        return "NOT KNOWN: that copy was not followed to the end"
    if not given.commands or (given.worth == "right" and table.positions[at].passes):
        return "solved, stop here. Right"
    ends = {
        "right": "This keeps the win",
        "detour": "This keeps the win, but not in the fewest commands",
        "loses": "LOSES: it throws the win away",
        "some lose": "SOME OF THESE LOSE",
        "unknown": "NOT KNOWN: it leads to a position that is open, or it could not be tried",
    }
    idle = {table.positions[at].after.get(move) for move in given.commands} == {at}
    end = "Here that changes nothing" if idle else ends[given.worth]
    return f"{leads(table, at, given.commands)}. {end}"


MARKS: dict[Worth, str] = {
    "loses": "   <<< files-only advice loses",
    "some lose": "   <<< some files-only advice loses",
    "unknown": "   <<< what files-only advice does is not known",
}


def position(table: Table, at: int) -> list[str]:
    here, start = table.positions[at], table.positions[0]
    given = advice(table, at)
    cut = "   (only after a power cut)" if here.needs_cut else ""
    state = grouped(facts(here.state)) if at == 0 else changes(start.state, here.state)
    rows = [("reached by", written(way(table, at)))] if at else [("", "the start")]
    rows += zip(chain(["state" if at == 0 else "changed"], repeat("")), state, strict=False)
    if here.passes:
        rows.append(("best", "nothing more to do"))
    elif best := table.best(at):
        rows.append(("best", leads(table, at, best)))
    losing = [move for move in table.moves if move in here.trusted_moves and _lost(table, here.after[move])]
    if losing and here.wins_in is not None:
        rows.append(("loses", leads(table, at, losing)))
    if says := advised(table, at):
        rows.append(("files say", says))
    head = f"{at:>3}  {verdict(table, at)}{cut}{MARKS.get(given.worth, '') if given else ''}"
    return [head, *(f"       {name:<11}{text}" for name, text in rows)]


def _lost(table: Table, at: int) -> bool:
    return table.positions[at].proven_lost


def counted(table: Table) -> Counter[str]:
    return Counter(
        "won" if one.wins_in is not None else "proven lost" if one.proven_lost else "open"
        for one in table.positions
    )


def headline(table: Table) -> str:
    kinds = counted(table)
    return (
        f"{table.name}: {len(table.positions)} positions, {kinds['won']} can be won, "
        f"{kinds['proven lost']} proven lost, {kinds['open']} open"
    )


def trusted(table: Table) -> bool:
    """Did the machines agree with each other, and did every lost position stay lost?

    An audit in which nothing could be run has not shown that.
    """
    audit = table.audit
    worked = any(audit.get(name) for name in ("merges_checked", "repeats_checked", "moves_from_lost"))
    return not (audit.get("different") or audit.get("repaired") or (audit.get("failed") and not worked))


def effort(table: Table) -> str:
    audit = table.audit
    checked = (
        f"{audit['merges_checked']} merges entered the other way, {audit['moves_compared']} moves "
        f"compared ({audit.get('cuts_compared', 0)} of them power cuts), {audit['different']} different"
        if audit
        else "none"
    )
    if "lost_checked" in audit:
        checked += (
            f"; {audit['moves_from_lost']} commands from {audit['lost_checked']} lost positions, "
            f"{audit['repaired']} repaired one"
        )
    if failed := audit.get("failed"):
        checked += f"; {failed} steps could not be run"
    return f"{table.machines} machines, {table.merged} merges. Audit: {checked}"


def tried(table: Table) -> str:
    """The same count as `solve.findings`, for one table."""
    seen = findings([table])
    return (
        f"Of the {seen.decisions} positions reached without a power cut where a win still needs a command, "
        f"files-only advice is as good as the best in {seen.files_right}, keeps the win with extra "
        f"commands in {seen.files_detour}, loses in {seen.files_wrong}, loses in part in {seen.files_split}, "
        f"is not known in {seen.files_unknown}, "
        f"says 'solved' too early in {seen.files_say_stop} and finds no way in {seen.files_silent}."
    )


def chart(table: Table) -> str:
    """The whole table as text."""
    top = [
        headline(table),
        effort(table),
        *table.audit_notes(),
        "",
        f"Every position was tried with these {len(table.moves)} commands, each in a whole copy of its own:",
        *(f"  {move}" for move in table.moves),
        "and with a power cut, which is what a files-only copy is.",
        "'Proven lost' holds for these commands only, on a machine where nothing is still going on.",
        "",
        "'command -> 4' leads to position 4. 'changed' is the difference from the start, position 0.",
        "'files say' is the best command according to files-only copies of that position.",
    ]
    blocks = ["\n".join(position(table, one.id)) for one in table.positions]
    return "\n\n".join(["\n".join(top), *blocks, tried(table)])


# A position as a real machine again.


class Strayed(RuntimeError):
    """The machine is not where the table says it should be."""


async def _expect(room: Room, broken: Incident, table: Table, at: int, step: str) -> State:
    state, wanted = await broken.state(room), table.positions[at].state
    if fingerprint(state) != fingerprint(wanted):
        raise Strayed(f"after {step} this is not position {at}: {'; '.join(changes(wanted, state))}")
    return state


async def reopen(engine: Engine, broken: Incident, table: Table, at: int) -> Room:
    """Arm a fresh machine and walk to a position, comparing the fingerprint after every step."""
    if list(broken.moves) != table.moves:
        raise Strayed(f"{table.name} was solved with other commands than this version has")
    room = await engine.start(broken.image)
    try:
        await broken.ready(room)
        await broken.arm(room)
        await _expect(room, broken, table, 0, "arming")
        for move, to in way(table, at):
            if move is None:
                room = await _cut(engine, broken, room)
            else:
                await room.run(move, user=broken.user, timeout=broken.move_seconds)
            await _expect(room, broken, table, to, move or "the power cut")
        return room
    except BaseException:
        await room.close()
        raise


async def _cut(engine: Engine, broken: Incident, room: Room) -> Room:
    """The same machine after a power cut: only its disk is left, and it boots again."""
    await room.flush()
    await room.hold()
    moment = await room.save("power-cut")
    try:
        after = await engine.open(moment, keep="files")
    finally:
        await engine.drop(moment)
    await room.close()
    try:
        await broken.ready(after)
        return after
    except BaseException:
        await after.close()
        raise


@dataclass(frozen=True)
class Seen:
    """One command, run in a whole copy of a position."""

    command: str
    who: str
    """Who recommends it. Empty: nobody but the reader."""
    result: Result
    before: State
    after: State
    to: int | None
    """The position it led to. None: the table does not hold it."""
    expected: int | None
    """The position it leads to in the table. None: the table did not try this command."""
    passes: bool
    """Graded anew, on this very copy."""

    def agrees(self, table: Table) -> bool:
        """Is this what the table says?"""
        if self.expected is not None and self.to != self.expected:
            return False
        return self.to is None or table.positions[self.to].passes in (None, self.passes)


async def in_copies(
    engine: Engine, broken: Incident, table: Table, at: int, room: Room, commands: Mapping[str, str]
) -> list[Seen]:
    """Run each command in its own whole copy of the room, {command: who recommends it}."""
    await room.flush()
    await room.hold()
    moment = await room.save(f"{table.name}-{at}-again")
    known = {fingerprint(one.state): one.id for one in table.positions}

    async def one(command: str, who: str) -> Seen:
        copy = await engine.open(moment)
        try:
            result = await copy.run(command, user=broken.user, timeout=broken.move_seconds)
            after = await broken.state(copy)
            to, expected = known.get(fingerprint(after)), table.positions[at].after.get(command)
            # Last, because grading may change the copy.
            passes = await broken.passes(copy)
            return Seen(command, who, result, table.positions[at].state, after, to, expected, passes)
        finally:
            await copy.close()

    try:
        return await together(one(command, who) for command, who in commands.items())
    finally:
        await engine.drop(moment)


def chosen(table: Table, at: int, asked: Sequence[str]) -> dict[str, str]:
    """Replace `@files` and `@best` by commands. A command both recommend is run once."""
    who: dict[str, list[str]] = {}
    given = advice(table, at)
    for one in asked:
        if one == "@files":
            if given is None or not given.commands:
                raise ValueError(f"files-only copies recommend no command at position {at}")
            who.setdefault(given.commands[0], []).append("files-only copies")
        elif one == "@best":
            if table.positions[at].passes or not table.best(at):
                raise ValueError(f"position {at} is {verdict(table, at)}: no command is best")
            who.setdefault(table.best(at)[0], []).append("the solved table")
        else:
            who.setdefault(one, [])
    return {command: " and ".join(dict.fromkeys(some)) for command, some in who.items()}


def judged(table: Table, seen: Seen) -> str:
    if seen.to is None:
        return "not in the table"
    return f"position {seen.to}, {verdict(table, seen.to)}"


def told(table: Table, seen: Seen) -> str:
    """Before and after of one command."""
    output = seen.result.output.strip().splitlines() or ["(no output)"]
    lines = [
        f"$ {seen.command}" + (f"      (recommended by {seen.who})" if seen.who else ""),
        *(f"  {line}" for line in output),
        f"  [exit code {seen.result.code}]",
        "",
        "  before     " + "\n             ".join(grouped(facts(seen.before))),
        "  changed    " + "\n             ".join(changes(seen.before, seen.after) or ["nothing"]),
        f"  table      {judged(table, seen)}",
        f"  grader     asked again on this copy: {'passes' if seen.passes else 'does not pass'}",
    ]
    if not seen.agrees(table):
        lines.append(f"  DIFFERS    the table expected position {seen.expected}")
    return "\n".join(lines)


# The same as Markdown, for the summary page of a workflow run.


def cell(text: str) -> str:
    return re.sub(r"\s+", " ", text).replace("|", "\\|")


def rows(head: Sequence[str], body: Iterable[Sequence[str]]) -> str:
    lines = [head, ["---"] * len(head), *body]
    return "\n".join(f"| {' | '.join(map(cell, line))} |" for line in lines)


def _audit_warning(table: Table) -> str:
    return "".join(f"{note}\n\n" for note in table.audit_notes())


def solved_page(table: Table) -> str:
    kinds, seen = counted(table), findings([table])
    counts = [
        ("positions", len(table.positions)),
        ("can be won", kinds["won"]),
        ("proven lost", kinds["proven lost"]),
        ("open", kinds["open"]),
        ("machines used", table.machines),
        ("merges audited / commands that then acted differently", _audited(table)),
        ("positions where a command is still needed", seen.decisions),
        ("... files-only advice is as good as the best", seen.files_right),
        ("... files-only advice keeps the win, with extra commands", seen.files_detour),
        ("... files-only advice loses", seen.files_wrong),
        ("... some files-only advice loses", seen.files_split),
        ("... what files-only advice does is not known", seen.files_unknown),
        ("... files-only copies say 'solved' too early", seen.files_say_stop),
        ("... files-only copies find no way", seen.files_silent),
    ]
    body = rows(["", table.name], [(name, str(count)) for name, count in counts])
    top = f"## {table.name}\n\n{_audit_warning(table)}{body}\n\n<details><summary>The map</summary>"
    return f"{top}\n\n```text\n{chart(table)}\n```\n\n</details>\n"


def _audited(table: Table) -> str:
    audit = table.audit
    return f"{audit['merges_checked']} / {audit['different']}" if audit else "none"


def opened_page(table: Table, at: int, seen: Sequence[Seen]) -> str:
    body = [
        (
            f"`{one.command}`",
            one.who or "-",
            "; ".join(changes(one.before, one.after) or ["nothing"]),
            judged(table, one),
            "passes" if one.passes else "does not pass",
            "yes" if one.agrees(table) else "NO",
        )
        for one in seen
    ]
    head = ["Command", "Recommended by", "What changed", "Table", "Grader on this copy", "Agree"]
    return (
        f"### {table.name}, position {at}, opened again\n\n"
        f"{_audit_warning(table)}"
        f"A fresh machine, armed and brought here by: {written(way(table, at))}. "
        f"Its fingerprint is the expected one. Each command ran in its own whole copy.\n\n"
        f"{rows(head, body)}\n"
    )


# The command line.


def options() -> argparse.ArgumentParser:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("--family", default="export_job", choices=list(problems.FAMILIES))
    ask.add_argument("--seed", type=int, default=1)
    ask.add_argument("--table", type=Path, help="a saved table, instead of solving")
    ask.add_argument("--out", type=Path, help="folder to save a newly solved table in")
    ask.add_argument("--at", type=int, help="open this position again as a real machine")
    ask.add_argument(
        "--then", action="append", default=[], help="run this in a copy of it: a command, @files or @best"
    )
    ask.add_argument("--summary", type=Path, help="also append the result to this file, as Markdown")
    ask.add_argument("--image", default=os.environ.get("ROOM_IMAGE"))
    ask.add_argument("--rooms", type=int, default=12, help="machines at once")
    ask.add_argument("--audits", type=int, default=2, help="merges to check")
    ask.add_argument("--max-positions", type=int, default=400)
    return ask


def engine_for(given: argparse.Namespace) -> Engine:
    from .engine.virtax import Shape, VirtaxEngine  # a saved table can be read without Virtax

    login = (os.environ["ROOM_USER"], os.environ["ROOM_TOKEN"]) if "ROOM_TOKEN" in os.environ else None
    return VirtaxEngine(Shape(memory=384 << 20), at_once=given.rooms, credentials=login)


async def play(
    given: argparse.Namespace, engine: Engine | None, broken: Incident | None, table: Table | None
) -> int:
    """0: a newly solved table is complete, its audit found nothing, and every machine did what it says."""
    pages, good = [], table is None or trusted(table)
    if table is None:
        began = time.monotonic()
        table = await Solver(engine, broken, max_positions=given.max_positions).solve(audits=given.audits)
        print(f"solved in {time.monotonic() - began:.0f} s", flush=True)
        good = table.complete and trusted(table)
        if given.out:
            given.out.mkdir(parents=True, exist_ok=True)
            (given.out / f"{table.name}.json").write_text(json.dumps(table.to_dict()))
        pages.append(solved_page(table))
        print(chart(table), flush=True)
    elif given.at is None:
        pages.append(solved_page(table))
        print(chart(table))
    if not trusted(table):
        print(
            f"\nDo not trust this table: its audit found machines that did not act as it says. {table.audit}"
        )
    if given.at is not None:
        if not 0 <= given.at < len(table.positions):
            raise ValueError(f"{table.name} has positions 0 to {len(table.positions) - 1}")
        commands = chosen(table, given.at, given.then)
        began = time.monotonic()
        room = await reopen(engine, broken, table, given.at)
        try:
            spent = time.monotonic() - began
            print(
                f"\n{table.name}, position {given.at}: a fresh machine is there after {spent:.0f} s, ", end=""
            )
            print("and its fingerprint is the expected one.\n")
            print("\n".join(position(table, given.at)), flush=True)
            seen = await in_copies(engine, broken, table, given.at, room, commands) if commands else []
        finally:
            await room.close()
        for one in seen:
            print(f"\n{told(table, one)}")
        good = good and all(one.agrees(table) for one in seen)
        pages.append(opened_page(table, given.at, seen))
    if given.summary:
        with given.summary.open("a") as file:
            file.write("\n".join([*pages, ""]))
    return 0 if good else 1


async def main() -> int:
    ask = options()
    given = ask.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    if given.then and given.at is None:
        ask.error("--then needs --at")
    try:
        table = load(given.table) if given.table else None
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        ask.error(f"{given.table} is not a solved table: {error!r}")
    family, seed = given.family, given.seed
    needs_machine = table is None or given.at is not None
    if table and needs_machine:
        family, _, number = table.name.rpartition("-")
        if family not in problems.FAMILIES:
            ask.error(f"{table.name} is no incident of ours: its map can be read, but not opened again")
        seed = int(number)
    if needs_machine and not given.image:
        ask.error("no room image: give --image or set ROOM_IMAGE (scripts/room-image.sh does)")
    try:
        broken = incident(problems.make(family, seed), given.image) if needs_machine else None
    except NotImplementedError as error:
        ask.error(str(error))
    engine = None
    try:
        if needs_machine:
            made = engine_for(given)
            await made.reach()
            engine = made  # from now on there is something to remove
        return await play(given, engine, broken, table)
    except ModuleNotFoundError as error:
        print(f"{error}. Install Virtax's client first: uv sync --extra virtax", file=sys.stderr)
        return 3
    except (EngineError, Strayed, ValueError) as error:
        print(f"no result: {error}")
        return 1
    finally:
        if engine:
            await engine.close()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
