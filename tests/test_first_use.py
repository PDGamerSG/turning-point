"""What somebody meets who uses this for the first time, or stops it half way."""

import asyncio
import json
import os
import signal
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest
from test_check import FILE, boot, shell

from turning_point import check, play
from turning_point.check import incident, read, report, verdicts
from turning_point.describe import trial
from turning_point.engine import EngineError, Result
from turning_point.engine import docker as boxes
from turning_point.engine.base import TIMED_OUT, ended
from turning_point.engine.fake import FakeEngine
from turning_point.gate import Gate
from turning_point.solve import Solver

ROOT = Path(__file__).parent.parent
TWO = FILE.replace(', "look twice"', "")


def run(*words, **env):
    return subprocess.run(
        [sys.executable, "-m", *words], cwd=ROOT, env=os.environ | env, capture_output=True, text=True
    )


def fake_docker(folder: Path, script: str) -> str:
    """A PATH on which `docker` is this script."""
    (folder / "docker").write_text(f"#!/bin/sh\n{script}\n")
    (folder / "docker").chmod(0o755)
    return f"{folder}:{os.environ['PATH']}"


# Docker


async def test_what_docker_says_while_it_fetches_an_image_is_not_the_name_of_the_machine(
    tmp_path, monkeypatch
):
    says = "echo \"Unable to find image 'x' locally\" >&2; echo 0123abcd"
    monkeypatch.setenv("PATH", fake_docker(tmp_path, says))
    assert (await boxes.DockerEngine().start("x")).id == "0123abcd"


async def test_what_docker_says_when_it_fails_is_still_told(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", fake_docker(tmp_path, "echo no such image >&2; exit 125"))
    with pytest.raises(EngineError, match="docker run: no such image"):
        await boxes.DockerEngine().start("x")


def test_without_a_running_docker_the_check_says_so_and_ends_with_2(tmp_path):
    path = fake_docker(tmp_path, "echo cannot connect to the Docker daemon >&2; exit 1")
    done = run("turning_point.check", "docs/template/incident.toml", "--docker", PATH=path)
    assert done.returncode == 2 and "Traceback" not in done.stderr
    assert "cannot connect to the Docker daemon" in done.stdout + done.stderr


@pytest.mark.parametrize(
    "code, seconds, is_it", [(143, 20.1, 124), (137, 21, 124), (143, 3, 143), (1, 30, 1)]
)
def test_the_timeout_of_alpine_is_known_by_the_time_it_took(code, seconds, is_it):
    """BusyBox ends the command itself, so the code is 143 there and not 124."""
    assert ended(code, seconds, 20) == is_it


async def test_a_check_that_hangs_on_alpine_is_no_answer(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", fake_docker(tmp_path, '[ "$1" = exec ] && sleep 0.3 && exit 143; echo true'))
    done = await boxes.DockerRoom(boxes.DockerEngine(), "m").run("slow", timeout=0.2)
    assert done.code == TIMED_OUT


# An incident file of your own

ORDERS = """
name = "shop"
image = "toy"
arm = ["arm"]
moves = ["start"]
state = "state"
passes = "solved"
quiet_seconds = 0
"""


class Shop:
    """Its check places an order, as the guide allows."""

    check = None

    def __init__(self):
        self.up, self.orders = True, 0

    async def run(self, command, *, user="ops", timeout=20):
        if command == "arm":
            self.up = False
        elif command == "start":
            if user == "clrek":
                return Result(1, "unable to find user clrek")
            self.up = True
        elif command == "state":
            return Result(0, json.dumps({"up": self.up, "orders": self.orders}))
        elif command == "solved":
            if self.check:
                return self.check
            self.orders += self.up
            return Result(0 if self.up else 1, "")
        return Result(0, "")

    async def cut(self): ...
    async def close(self): ...


async def tried(text=ORDERS, made=Shop):
    async def start():
        return made()

    return await trial(start, read(text), say=lambda line: None)


async def test_a_check_that_changes_the_machine_is_no_mistake():
    assert (await tried()).faults == []


async def test_what_a_broken_check_prints_is_shown():
    class Typo(Shop):
        check = Result(2, "/incident/solved.sh: line 5: syntax error: unexpected end of file")

    found = await tried(made=Typo)
    assert "syntax error: unexpected end of file" in "\n".join(found.doubts)


async def test_the_reason_why_a_command_fails_is_shown():
    found = await tried(ORDERS + 'user = "clrek"\n')
    assert "unable to find user clrek" in "\n".join(found.lines)


# Ended early


class Slow(FakeEngine):
    """It tells when a copy runs, and whether all was removed at the end."""

    def __init__(self, *_, **__):
        super().__init__(boot, shell)

    async def reach(self): ...

    async def moment_of(self, machine):
        room = await self.start("toy")
        await room.run("arm")
        return await room.save("yours")

    async def open(self, moment, *, keep="whole"):
        room = await super().open(moment, keep=keep)
        os.kill(os.getpid(), signal.SIGTERM)
        await asyncio.sleep(5)
        return room

    async def close(self):
        await super().close()
        print("all removed", flush=True)


def test_a_gate_that_is_ended_removes_its_copies(tmp_path):
    (tmp_path / "i.toml").write_text(TWO)
    script = (
        "import sys, types, runpy; sys.path.insert(0, 'tests'); import test_first_use as t;"
        "sys.modules['turning_point.engine.virtax'] = "
        "types.SimpleNamespace(VirtaxEngine=t.Slow, Shape=lambda **k: None);"
        f"sys.argv = ['gate', {str(tmp_path / 'i.toml')!r}, '--machine', 'm', 'resume'];"
        "runpy.run_module('turning_point.gate', run_name='__main__')"
    )
    done = subprocess.run([sys.executable, "-c", script], cwd=ROOT, capture_output=True, text=True)
    assert "all removed" in done.stdout and done.returncode == 143, done.stderr


def test_a_docker_check_that_is_ended_removes_its_machine(tmp_path):
    log = tmp_path / "log"
    does = f'echo "$1" >> {log}; case "$1" in run|ps) echo abc ;; exec) kill -TERM $PPID; sleep 3 ;; esac'
    path = fake_docker(tmp_path, does)
    done = run("turning_point.check", "docs/template/incident.toml", "--docker", PATH=path)
    assert "rm" in log.read_text().split() and "Traceback" not in done.stderr
    assert done.returncode == 143


# Answers


@pytest.fixture
def toy(monkeypatch, tmp_path):
    """The command line with a toy in place of Virtax."""
    import types

    class Toy(FakeEngine):
        def __init__(self, *_, **__):
            super().__init__(boot, shell)

        async def reach(self): ...

    module = types.SimpleNamespace(VirtaxEngine=Toy, Shape=lambda **_: None)
    monkeypatch.setitem(sys.modules, "turning_point.engine.virtax", module)
    (tmp_path / "i.toml").write_text(TWO)
    monkeypatch.setattr(check, "_end_politely", lambda: None)
    return lambda *words: monkeypatch.setattr(sys, "argv", ["check", str(tmp_path / "i.toml"), *words])


async def test_the_folder_for_the_table_is_made(toy, tmp_path, capsys):
    toy("--table", str(tmp_path / "new" / "table.json"))
    assert await check.main() == 1  # one command is a danger
    assert json.loads((tmp_path / "new" / "table.json").read_text())["name"] == "payout"


async def test_a_table_that_cannot_be_written_does_not_cost_the_answer(toy, tmp_path, capsys):
    (tmp_path / "file").write_text("")
    toy("--table", str(tmp_path / "file" / "table.json"))
    assert await check.main() == 2
    shown = capsys.readouterr()
    assert "DANGER" in shown.out and "could not be saved" in shown.err


def config(state, command, user):
    """Only a command that is not in the runbook makes `start` work."""
    if command == "repair":
        state.disk["good"] = True
    elif command == "start":
        state.memory["up"] = state.disk["good"]
    elif command == "state":
        return Result(0, json.dumps({"good": state.disk["good"], "up": state.memory["up"]}))
    elif command == "solved":
        return Result(0 if state.memory["up"] else 1, "")
    return Result(0, "")


def off(state):
    state.disk.setdefault("good", False)
    state.memory["up"] = False


STUCK = ORDERS.replace('arm = ["arm"]\n', "")


async def test_the_gate_lets_a_command_through_that_opens_a_way_out():
    engine = FakeEngine(off, config)
    room = await engine.start("toy")
    answer = await Gate(engine, incident(read(STUCK))).ask(room, "repair")
    assert (answer.verdict, answer.why) == ("SAFE", "1 more command needed after it")


async def test_where_nothing_wins_the_reason_is_not_that_it_was_not_followed():
    table = await Solver(FakeEngine(off, config), incident(read(STUCK + 'arm = ["x"]\n'))).solve()
    table.positions[0].after["start"] = 1
    table.positions.append(replace(table.positions[0], id=1, after={"start": 1}))
    [(_, word, why)] = verdicts(table)
    assert word == "UNKNOWN" and "not followed" not in why and "nothing on the list" in why


class NoBoot(FakeEngine):
    async def open(self, moment, *, keep="whole"):
        if keep == "files":
            raise EngineError("it does not boot again")
        return await super().open(moment, keep=keep)


def capped(state, command, user):
    """Without `beyond_repair`, so a loss is known only because every command was followed."""
    state.disk["paid"] = min(2, state.disk["paid"])
    if command == "state":
        return Result(0, json.dumps({"work": state.memory["work"], "paid": state.disk["paid"]}))
    return shell(state, command, user)


async def test_a_failed_power_cut_does_not_hide_a_command_that_loses():
    """No verdict on a command rests on the copy of the disk alone."""
    table = await Solver(NoBoot(boot, capped), incident(read(TWO))).solve(audits=3)
    assert {move: word for move, word, _ in verdicts(table)} == {"resume": "SAFE", "resubmit": "DANGER"}
    assert not table.complete, "it must still be told that something could not be tried"
    assert table.audit["failed"] == 0 and table.audit["merges_checked"] and not table.audit["cuts_compared"]
    assert "A copy of the disk alone could not be tried" in report(table)


# Saved tables


@pytest.mark.parametrize("name", ["nope.json", "results", "results/exam.json"])
def test_a_wrong_path_to_a_table_is_told_in_one_line(name):
    done = run("turning_point.play", "--table", name)
    assert done.returncode == 2 and "Traceback" not in done.stderr and name in done.stderr


@pytest.mark.parametrize("words, code", [(["nope"], 2), (["--help"], 0)])
def test_paper_explains_itself(words, code):
    done = run("turning_point.paper", *words)
    assert done.returncode == code and "Traceback" not in done.stderr


async def test_an_audit_that_checked_nothing_is_not_trusted(capsys):
    table = await Solver(FakeEngine(boot, shell), incident(read(TWO))).solve(audits=2)
    assert play.trusted(table)
    table.audit |= {"failed": 3, "merges_checked": 0, "repeats_checked": 0, "moves_from_lost": 0}
    assert not play.trusted(table) and "3 steps could not be run" in play.effort(table)


async def test_an_incident_without_a_result_is_not_a_finished_job(monkeypatch, tmp_path):
    pytest.importorskip("virtax")
    from turning_point import solve_job
    from turning_point.engine import EngineError
    from turning_point.solve import Position, Table

    class Engine:
        def __init__(self, *_, **__): ...
        async def close(self): ...

    class Solver:
        def __init__(self, engine, one, **_):
            self.name = one.name

        async def solve(self, **_):
            if self.name.endswith("-1"):
                raise EngineError("no room")
            return Table(self.name, ["x"], [Position(0, {}, 0, passes=True, wins_in=0)])

    monkeypatch.setattr(solve_job, "VirtaxEngine", Engine)
    monkeypatch.setattr(solve_job, "Solver", Solver)
    words = ["solve_job", "--image", "x", "--families", "export_job", "--out", str(tmp_path), "--seeds"]
    monkeypatch.setattr("sys.argv", [*words, "0:1"])
    assert await solve_job.main() == 0
    monkeypatch.setattr("sys.argv", [*words, "0:2"])
    assert await solve_job.main() == 1
