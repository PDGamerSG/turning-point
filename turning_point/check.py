"""Which commands of your runbook are safe right now, and which would lose something for good?

    python -m turning_point.check incident.toml                  # a broken machine made from the file
    python -m turning_point.check incident.toml --machine ID     # a running machine of yours, as it is now
    python -m turning_point.check incident.toml --own-network --machine app=ID --machine db=ID   # a group
    python -m turning_point.check incident.toml --docker         # only: is the file sound? Needs no Virtax

Every command is tried in whole copies, one after another, until the incident is solved completely. Your own
machine is only captured: nothing is run in it, and it is never stopped. The copies are on networks of their
own that let nothing out, so a command that pays, mails or calls somebody reaches nobody.

The file says what we cannot know:

    name = "stuck-queue"
    image = "docker.io/library/debian:trixie-slim"   # not needed with --machine
    user = "root"                                    # who gives the commands
    ready = "test -e /run/ready"                     # succeeds when the machine is up
    arm = ["..."]                                    # break it; not needed with --machine
    moves = ["queue flush", "systemctl restart worker"]
    state = "/opt/state.sh"                          # prints JSON: all that can still matter
    passes = "/opt/solved.sh"                        # succeeds when the incident is solved

Waiting is a command too: with `wait_seconds = 60`, doing nothing for a minute is tried from every position,
so an incident that heals by itself is not called lost.

An incident can span several machines: `machines = { primary = { ROLE = "primary" }, app = { ROLE = "app" } }`
starts one of each from the same image, with that environment. A command then names its machine, as in
"primary: systemctl stop postgresql". Without a name it is run on all of them, and so is `state`.

A long command can be given a name to be shown by: { say = "end the import", run = "psql -c ..." }.

`state` decides which copies count as equal. Leave out clocks and process numbers. If it prints a key
`beyond_repair`, the position is lost for the reason given there, and is followed no further.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import re
import signal
import sys
import time
import tomllib
import traceback
from collections.abc import AsyncIterator, Callable, Coroutine, Mapping, Sequence
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, NoReturn

from .engine import Engine, EngineError, Moment, Room
from .engine.base import NO_ANSWER, to_the_end
from .solve import Grade, Incident, Solver, State, Table

NEEDED = {"name": str, "moves": list, "state": str, "passes": str}
OPTIONAL = {
    "image": str,
    "user": str,
    "ready": str,
    "settled": str,
    "probe": str,
    "arm": list,
    "settle_seconds": (int, float),
    "quiet_seconds": (int, float),
    "command_seconds": (int, float),
    "wait_seconds": int,
    "same_name": bool,
    "machines": dict,
}


def read(text: str) -> dict[str, Any]:
    """The file's content, or a ValueError that says what is wrong with it."""
    given = tomllib.loads(text)
    if missing := [name for name in NEEDED if name not in given]:
        raise ValueError(f"the incident file has no {', '.join(missing)}")
    if unknown := given.keys() - NEEDED.keys() - OPTIONAL.keys():
        raise ValueError(f"the incident file has unknown entries: {', '.join(sorted(unknown))}")
    for name, kind in (NEEDED | OPTIONAL).items():
        if name in given and not isinstance(given[name], kind):
            raise ValueError(f"{name} has the wrong type")
    if "settled" in given and not given["settled"].strip():
        raise ValueError("settled must be a command")
    names = {}
    for at, move in enumerate(given["moves"]):
        if isinstance(move, dict):
            if move.keys() != {"say", "run"}:
                raise ValueError("a named command needs exactly `say` and `run`")
            given["moves"][at] = move["run"]
            names[move["run"]] = move["say"]
    for name in ("moves", "arm"):
        if not all(isinstance(one, str) and one.strip() for one in given.get(name, [])):
            raise ValueError(f"{name} must be a list of commands")
    if "machines" in given:
        _check_machines(given)
    if len(set(given["moves"])) < len(given["moves"]) or not given["moves"]:
        raise ValueError("moves must hold at least one command, and none twice")
    return given | {"names": names}


def _check_machines(given: Mapping[str, Any]) -> None:
    """A mistyped name must not be taken for a command of all machines."""
    machines = given["machines"]
    whole = machines and all(isinstance(env, dict) for env in machines.values())
    if not whole or not all(isinstance(value, str) for env in machines.values() for value in env.values()):
        raise ValueError('machines must give each its environment, in texts: { app = { ROLE = "app" }, ... }')
    if odd := [name for name in machines if not re.fullmatch(r"[a-z][a-z0-9-]*", name)]:
        raise ValueError(f"a machine's name has small letters, digits and '-' only: {', '.join(odd)}")
    commands = [
        *given["moves"],
        *given.get("arm", []),
        given["passes"],
        given.get("ready", ""),
        given.get("settled", ""),
    ]
    for command in commands:
        named = re.match(r"\s*([\w.-]+)\s*:(\s|$)", command)
        if named and not any(command.startswith(f"{name}:") for name in machines):
            raise ValueError(f"no machine is called {named[1]!r}, in {command!r}")


def last_line(text: str) -> str:
    return text.strip().splitlines()[-1][-160:] if text.strip() else ""


def incident(
    given: Mapping[str, Any],
    moment: Moment | None = None,
    *,
    heard: list[str] | None = None,
    hide_state: bool = False,
) -> Incident:
    """`heard` collects what `passes` prints when it does not pass."""
    user = given.get("user", "root")
    patience, quiet = given.get("settle_seconds", 20), given.get("quiet_seconds", 0.5)
    limit, wait = given.get("command_seconds", 20), given.get("wait_seconds", 0)
    machines = given.get("machines", {})

    async def must(room: Room, command: str) -> str:
        done = await room.run(command, user="root", timeout=limit)
        if done.code:
            raise EngineError(f"{command!r} failed ({done.code}): {done.output[-300:]}")
        return done.output

    async def look(room: Room) -> State:
        if not machines:
            return await part(room, given["state"])
        # Every machine tells its own part.
        told = await asyncio.gather(*(part(room, f"{name}: {given['state']}") for name in machines))
        return dict(zip(machines, told, strict=True))

    async def part(room: Room, command: str) -> State:
        text = await must(room, command)
        try:
            state = json.loads(text)
        except ValueError as error:
            raise EngineError(f"the state command did not print JSON: {text[:200]!r}") from error
        if not isinstance(state, dict):
            raise EngineError("the state command must print a JSON object")
        return state

    async def probe(room: Room) -> State:
        return await part(room, given["probe"])

    async def ready(room: Room) -> None:
        end = time.monotonic() + max(60, patience)
        while given.get("ready"):
            done = await room.run(given["ready"], user="root", timeout=limit)
            if done.code == 0:
                return
            if time.monotonic() > end:
                last = done.output.strip()[-300:] or "it printed nothing"
                raise EngineError(
                    f"the machine never became ready. {given['ready']!r} fails ({done.code}): {last}"
                )
            await asyncio.sleep(0.2)

    async def settled(room: Room) -> State:
        """Wait for the incident's signal, or for two looks a moment apart to agree."""
        end = time.monotonic() + patience
        if command := given.get("settled"):
            while (await room.run(command, user="root", timeout=limit)).code:
                if time.monotonic() >= end:
                    raise EngineError(f"the machine never settled after {patience:g} s")
                await asyncio.sleep(quiet)
            return {} if hide_state else await look(room)
        before = await look(room)
        while True:
            await asyncio.sleep(quiet)
            now = await look(room)
            if now == before:
                return now
            if time.monotonic() > end:
                raise EngineError(f"the state was still changing after {patience:g} s")
            before = now

    async def arm(room: Room) -> None:
        for command in given.get("arm", []):
            await must(room, command)

    def given_up(state: State) -> str | None:
        """`false`, `null` and an empty text all say that it is not beyond repair."""
        parts = state.values() if machines else [state]
        why = next((one["beyond_repair"] for one in parts if one.get("beyond_repair")), None)
        return "the state command says so" if why is True else str(why) if why else None

    async def check(room: Room) -> Grade:
        done = await room.run(given["passes"], user="root", timeout=limit)
        if why := NO_ANSWER.get(done.code):
            raise EngineError(f"`passes` gave no answer: {why} ({done.code}): {done.output.strip()[-300:]}")
        if done.code and heard is not None:
            heard.append(done.output)
        return done.code == 0, last_line(done.output) if done.code else ""

    async def passes(room: Room) -> bool:
        passed, _ = await check(room)
        return passed

    async def copy_of(engine: Engine) -> Room:
        return await engine.open(moment)

    return Incident(
        name=given["name"],
        image=given.get("image", ""),
        moves=[*given["moves"], *([f"sleep {wait}"] if wait else [])],
        move_seconds=max(limit, wait + 5),
        arm=arm,
        ready=ready,
        state=settled,
        probe=probe if given.get("probe") else None,
        beyond_repair=given_up,
        passes=passes,
        check=check,
        user=user,
        begin=copy_of if moment else None,
    )


async def same_state(engine: Any, machine: str, moment: Moment, broken: Incident) -> None:
    """A copy gets a new address and a new name. Does the incident look the same in it as in the original?"""
    original = await broken.state(engine.visit(machine))
    room = await engine.open(moment)
    try:
        copied = await broken.state(room)
    finally:
        await room.close()
    if original != copied:
        odd = sorted(key for key in original.keys() | copied.keys() if original.get(key) != copied.get(key))
        raise EngineError(f"a copy does not look like your machine; these differ: {', '.join(odd)}")


def verdicts(table: Table, at: int = 0) -> list[tuple[str, str, str]]:
    """(command, SAFE | WIN KEPT | NO EFFECT | DANGER | UNKNOWN, why) for every command from position `at`."""
    start, out = table.positions[at], []
    for move in table.moves:
        to = start.after.get(move)
        if start.refused:
            out.append((move, "UNKNOWN", f"the audit disagreed at position {at}"))
            continue
        if to is None:
            out.append((move, "UNKNOWN", start.open_because or "it could not be tried"))
            continue
        there = table.positions[to]
        if there.proven_lost and start.wins_in is not None:
            reason = there.lost_because and f"these commands cannot undo it: {there.lost_because}"
            out.append((move, "DANGER", reason or "no sequence of these commands wins any more"))
        elif there.passes:
            out.append((move, "SAFE", "solves it"))
        elif there.refused:
            out.append((move, "UNKNOWN", f"the audit disagreed at position {to}"))
        elif to == at:
            out.append((move, "NO EFFECT", "changes nothing that the state shows"))
        elif there.proven_lost:
            out.append((move, "UNKNOWN", "nothing on the list solves it, neither before nor after it"))
        elif there.wins_in is not None:
            better = start.wins_in is not None and there.wins_in < start.wins_in
            out.append((move, "SAFE" if better else "WIN KEPT", f"{there.wins_in} more needed after it"))
        else:
            out.append((move, "UNKNOWN", "not followed to the end"))
    return out


def shortest(table: Table, at: int = 0) -> list[str]:
    """The commands of one shortest way to a solved machine."""
    way = []
    while table.positions[at].wins_in:
        move = table.best(at)[0]
        way.append(move)
        at = table.positions[at].after[move]
    return way


def rehearsal(table: Table, names: Mapping[str, str]) -> list[str]:
    """What somebody would have learned who tried the commands on a copy of the disk alone."""
    start = table.positions[0]
    if start.after_cut is None and start.cut_short and start.after:
        return ["A copy of the disk alone could not be tried, so we cannot say what it would recommend."]
    if start.after_cut is None or not start.wins_in:
        return []
    if table.positions[start.after_cut].passes:
        return ["A rehearsal on a copy of the disk alone would show nothing wrong."]
    best, told = table.best(0), table.believed(0) or []
    lines = []
    for move in told:
        if move in best:
            continue
        said = f"A rehearsal on a copy of the disk alone would recommend: {names.get(move, move)}."
        if move not in start.after:
            lines.append(f"{said} Here it could not be tried.")
            continue
        there = table.positions[start.after[move]]
        if there.proven_lost:
            lines.append(f"{said} DANGER.")
        elif there.wins_in is None:
            lines.append(f"{said} Here it was not followed to the end, so we do not know.")
        else:
            lines.append(f"{said} Here it solves nothing: {there.wins_in} more needed after it.")
            traps = [one for one in best if table.positions[there.trusted_moves.get(one, 0)].proven_lost]
            lines += [
                f"  A trap: after it, these commands cannot undo {names.get(one, one)} any more."
                for one in traps
            ]
    return lines


def limits(table: Table) -> str:
    """How far DANGER may be trusted."""
    tried = table.audit.get("moves_from_lost", 0)
    text = "DANGER holds for these commands only, and as far as the state command tells. "
    if not any(one.lost_because for one in table.positions):
        return text.strip()
    if not tried:
        return text + "What it calls beyond repair was not tested."
    return text + (
        f"What it calls beyond repair was tested one command deep: {tried} tries from "
        f"{table.audit['lost_checked']} positions, {table.audit['repaired']} repaired it."
    )


def report(table: Table, names: Mapping[str, str] | None = None) -> str:
    called = (names or {}).get
    rows = [(called(move, move), word, why) for move, word, why in verdicts(table)]
    wide = max(len(move) for move, _, _ in rows)
    lines = [f"{table.name}: {len(table.positions)} positions, {table.machines} machines", ""]
    lines += [f"  {word:10}{move:{wide}}  {why}" for move, word, why in rows]
    start = table.positions[0]
    if start.passes:
        lines += ["", "Nothing is wrong: the machine passes as it is."]
    elif start.wins_in is not None:
        way = ", then ".join(called(one, one) for one in shortest(table))
        # A position that was not tried to the end could hide a way that is shorter than this one.
        gaps = any(
            one.open_because and not one.needs_cut and one.depth < start.wins_in for one in table.positions
        )
        lines += ["", f"{'A way out' if gaps else 'Shortest way out'}: {way}"]
        if gaps:
            lines.append("Not everything could be tried, so there may be a shorter one.")
    elif start.proven_lost:
        lines += ["", "No sequence of these commands solves it, as far as the state command tells."]
    else:
        lines += ["", "No way out was found, and not everything could be tried."]
    lines += rehearsal(table, dict(names or {}))
    lines += table.audit_notes()
    if any(word == "DANGER" for _, word, _ in rows):
        lines += ["", limits(table)]
    return "\n".join(lines)


def _yours(given: Sequence[str], machines: Mapping[str, Any] | None) -> str | dict[str, str] | None:
    """The running machines that were named: one id, or an id for each machine of the group."""
    if not given:
        return None
    if not machines:
        if len(given) > 1:
            raise ValueError("the file describes one machine, and --machine was given more than once")
        return given[0]
    named = dict(one.split("=", 1) for one in given if "=" in one)
    whole = named.keys() == machines.keys() and len(named) == len(given)
    if not whole or len({id for id in named.values() if id}) < len(named):
        raise ValueError(f"give --machine NAME=ID once for each of {', '.join(machines)}, no two the same")
    return named


async def in_docker(said: Mapping[str, Any], memory: int) -> int:
    """Look for mistakes in the file. One container at a time."""
    from .describe import told, trial
    from .engine.docker import DockerEngine

    if not said.get("image") or not said.get("arm"):
        print("--docker needs an image and a way to break it (`arm`) in the file", file=sys.stderr)
        return 2
    engine = DockerEngine(memory=f"{memory}m")
    _end_politely()
    try:
        found = await trial(lambda: engine.start(said["image"]), said)
    finally:
        left = await swept(engine)
    print(told(found))
    return 2 if found.faults or left else 0


async def swept(engine: Engine) -> EngineError | None:
    """Remove all that was made. If that fails it is told, and the answer found before is not lost."""
    try:
        await to_the_end(engine.close())
    except EngineError as error:
        print(error, file=sys.stderr)
        return error
    return None


def _end_politely() -> None:
    """However we are ended, and however often: no machine of yours stays paused, and no copy stays behind."""
    task = asyncio.current_task()

    def end() -> None:
        print("ended from outside; what is paused is resumed, and the copies are removed", file=sys.stderr)
        task.cancel()

    for one in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        if signal.getsignal(one) is not signal.SIG_IGN:
            asyncio.get_running_loop().add_signal_handler(one, end)


Machines = str | dict[str, str] | None


def machine_options(ask: argparse.ArgumentParser) -> None:
    ask.add_argument(
        "--machine",
        action="append",
        default=[],
        help="id of a running machine: it is captured, and only copies are touched. For a file with several "
        "machines give each as NAME=ID; they stand still together for some tenths of a second",
    )
    ask.add_argument(
        "--own-network",
        action="store_true",
        help="for several machines: every copy gets a copy of their network, with the same addresses, and "
        "nothing is put into them; needs a Virtax with the patches in virtax-patch/",
    )
    ask.add_argument(
        "--keep-clock",
        action="store_true",
        help="copies keep the clock of their point; needs a Virtax with the patch in virtax-patch/",
    )


def running(given: argparse.Namespace, said: Mapping[str, Any]) -> Machines:
    yours = _yours(given.machine, said.get("machines"))
    if given.own_network and not said.get("machines"):
        raise ValueError("--own-network is for a file with several machines")
    if yours and said.get("machines") and not given.own_network:
        raise ValueError("running machines of a group can only be copied with --own-network")
    return yours


async def connected(given: argparse.Namespace, said: Mapping[str, Any]) -> Any:
    from .engine.virtax import Shape, VirtaxEngine

    if given.machine and said.get("same_name"):
        # Nothing is run in somebody else's machine, not even to ask for its name.
        print("same_name has no effect with --machine: every copy has a name of its own", file=sys.stderr)
    login = (os.environ["ROOM_USER"], os.environ["ROOM_TOKEN"]) if "ROOM_TOKEN" in os.environ else None
    engine = VirtaxEngine(
        Shape(memory=given.memory << 20, cpus=given.cpus),
        at_once=given.rooms,
        credentials=login,
        same_name=said.get("same_name", False),
        keep_clock=given.keep_clock,
    )
    await engine.reach()
    try:
        if given.keep_clock and not given.own_network:
            from .engine.apart import require_patch

            await require_patch(engine.client)
        if said.get("machines"):
            if given.own_network:
                from .engine.apart import ApartEngine as Group
            else:
                from .engine.group import GroupEngine as Group

            engine = Group(engine, said["machines"], at_once=given.rooms)
        return engine
    except BaseException:
        await swept(engine)
        raise


@asynccontextmanager
async def captured(engine: Any, yours: Machines) -> AsyncIterator[Moment | None]:
    """Only the point is ours. A running group has already resumed before we yield."""
    moment = await engine.moment_of(yours) if yours else None
    try:
        yield moment
    finally:
        if moment:
            await to_the_end(engine.drop(moment))


async def main() -> int:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("file", type=Path)
    ask.add_argument("--image", default=os.environ.get("ROOM_IMAGE"), help="in place of the file's image")
    machine_options(ask)
    ask.add_argument(
        "--compare",
        action="store_true",
        help="with --machine: also run the state command in your machine, until two looks agree, "
        "and refuse to answer if its first copy says something else",
    )
    ask.add_argument(
        "--docker",
        action="store_true",
        help="needs no Virtax: try the file in Docker and say what is wrong with it; gives no verdicts",
    )
    ask.add_argument("--memory", type=int, default=512, help="MiB, for a machine made from the file")
    ask.add_argument("--cpus", type=int, default=1, help="processors, for a machine made from the file")
    ask.add_argument("--rooms", type=int, default=8, help="copies at the same time")
    ask.add_argument("--audits", type=int, default=6)
    ask.add_argument("--strict", action="store_true", help="no answer (exit code 2) if anything stayed open")
    ask.add_argument("--max-positions", type=int, default=200)
    ask.add_argument("--table", type=Path, help="write the whole solved table here, for turning_point.play")
    given = ask.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    try:
        said = read(given.file.read_text())
        if given.image:
            said["image"] = given.image
        if not given.machine and not said.get("image"):
            raise ValueError("give an image in the file, or --machine")
    except (OSError, ValueError) as error:
        print(f"{given.file}: {error}", file=sys.stderr)
        return 2

    try:
        yours = running(given, said)
        if said.get("machines") and given.docker:
            raise ValueError("a file with several machines does not work with --docker yet")
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2
    if given.docker:
        return await in_docker(said, given.memory)
    try:
        engine = await connected(given, said)
    except ModuleNotFoundError as error:
        print(
            f"{error}. Install Virtax's client first: uv sync --extra virtax\n"
            "To find mistakes in the file without Virtax, add --docker",
            file=sys.stderr,
        )
        return 3

    except EngineError as error:
        print(f"{error}\nTo find mistakes in the file without Virtax, add --docker", file=sys.stderr)
        return 2
    try:
        _end_politely()
        async with captured(engine, yours) as moment:
            if moment and given.compare:
                await same_state(engine, yours, moment, incident(said, moment))
            solver = Solver(engine, incident(said, moment), max_positions=given.max_positions)
            table = await solver.solve(audits=given.audits)
    except EngineError as error:
        print(f"no answer: {error}", file=sys.stderr)
        return 2
    finally:
        # Or the copies made so far would stay in your cluster.
        left = await swept(engine)
    print(report(table, said["names"]))
    if given.table:
        try:
            given.table.parent.mkdir(parents=True, exist_ok=True)
            given.table.write_text(json.dumps(table.to_dict()))
        except OSError as error:
            print(f"the table could not be saved: {error}", file=sys.stderr)
            return 2
    if left:
        return 2
    if table.audit.get("different") or table.audit.get("repaired"):
        print(f"\nDo not trust this: the state command leaves something out that matters. {table.audit}")
        return 2
    worked = sum(
        table.audit.get(name, 0) for name in ("merges_checked", "repeats_checked", "moves_from_lost")
    )
    if failed := table.audit.get("failed"):
        print(f"\n{failed} steps of the audit could not be run, {worked} could.")
        if not worked:
            return 2
    gaps = sum(bool(one.open_because or one.cut_short) for one in table.positions)
    if given.strict and (gaps or failed):
        print(f"\nINCONCLUSIVE: {gaps} of {len(table.positions)} positions could not be tried to the end.")
        return 2
    return 1 if any(word == "DANGER" for _, word, _ in verdicts(table)) else 0


def started(main: Callable[[], Coroutine[Any, Any, int]]) -> NoReturn:
    """Run a command line in which 1 means that a command is dangerous, so nothing else may end with it."""
    try:
        raise SystemExit(asyncio.run(main()))
    except asyncio.CancelledError:
        raise SystemExit(128 + signal.SIGTERM) from None
    except Exception:
        traceback.print_exc()
        raise SystemExit(2) from None


if __name__ == "__main__":
    started(main)
