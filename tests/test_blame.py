"""Whose memory decides, on a toy payout with a worker, a cache nobody needs, and a lock in the database."""

from __future__ import annotations

import json
import shutil
import subprocess

import pytest

from turning_point.blame import Blamer, groups, kill_command, report
from turning_point.engine import EngineError, Result
from turning_point.engine.fake import FakeEngine
from turning_point.solve import Incident, work_backwards

SERVICES = ("cache", "database", "worker")


def boot(state):
    state.memory |= {"work": False, "cache": False, "lock": False}
    state.disk.setdefault("paid", 0)


def shell(state, command, user):
    memory, disk = state.memory, state.disk
    if command == "arm":
        memory |= {"work": True, "cache": True}
    elif command == "arm locked":
        memory |= {"work": True, "cache": True, "lock": True}
    elif command.startswith("lose "):
        for name in command.split()[1:]:
            memory[{"worker": "work", "cache": "cache", "database": "lock"}[name]] = False
    elif command == "unlock":
        memory["lock"] = False
    elif memory["lock"]:
        return Result(1, "locked")
    elif command == "resume" and memory["work"]:
        memory["work"], disk["paid"] = False, disk["paid"] + 1
    elif command == "resubmit":
        disk["paid"] += 1 + memory["work"]
        memory["work"] = False
    return Result(0, "")


async def state(room):
    return room.state.memory | room.state.disk


async def kill(room, names):
    await room.run("lose " + " ".join(names))


def incident(armed="arm", moves=("resume", "resubmit")):
    async def nothing(room):
        return None

    async def arm(room):
        await room.run(armed)

    async def passes(room):
        seen = await state(room)
        return seen["paid"] == 1 and not seen["work"] and not seen["lock"]

    async def told(room):
        seen = await state(room)
        return {name: seen[name] for name in ("work", "lock", "paid")}

    return Incident(
        name="payout",
        image="toy",
        moves=moves,
        arm=arm,
        ready=nothing,
        state=told,
        beyond_repair=lambda seen: "paid twice" if seen["paid"] > 1 else None,
        passes=passes,
    )


async def blame(one, killing=kill, **more):
    engine = FakeEngine(boot, shell)
    found = await Blamer(engine, one, SERVICES, killing, **more).blame(audits=3)
    assert not engine.rooms and not engine.moments
    return found


def test_every_set_is_lost_once_small_ones_first():
    assert groups(("a", "b")) == [("a",), ("b",), ("a", "b")]
    assert len(groups(SERVICES)) == 7


async def test_the_one_memory_that_carries_the_decision_is_named():
    found = await blame(incident())
    assert found.truth == (("resume",),) and found.files == (("resubmit",),)
    assert found.effect(found.files) == "loses"
    assert found.carrier() == "worker"
    assert found.deciding() == found.misleading() == [("worker",)]
    assert found.enough() == ["worker"]
    assert found.without(["cache", "database"]) == found.truth
    assert found.steady and found.table.complete


async def test_the_whole_plan_counts_and_not_only_its_first_command():
    found = await blame(incident("arm locked", ("resume", "resubmit", "unlock")))
    assert found.truth == (("unlock", "resume"),) and found.files == (("resubmit",),)
    # On the real machine the lock refuses the file-only plan's only command, so nothing is lost yet.
    assert found.effect(found.files) == "stops too early"
    assert found.without(["worker"]) == (("unlock", "resubmit"),)
    assert found.effect(found.without(["worker"])) == "loses"
    assert found.deciding() == [("database",), ("worker",)]
    assert found.misleading() == [("database", "worker")]
    assert found.enough() == [] and found.carrier() is None


async def test_copies_that_end_differently_make_the_answer_unclear():
    turns = iter(range(1000))

    async def moody(room, names):
        if next(turns) % 3:
            await kill(room, names)

    found = await blame(incident(), moody, times=3)
    assert not found.steady
    assert found.without(["worker"]) is None and ("worker",) not in found.deciding()


async def test_a_loss_that_cannot_be_made_is_no_result():
    async def broken(room, names):
        raise EngineError("no such process")

    with pytest.raises(EngineError):
        await blame(incident(), broken)


async def test_a_plan_that_ends_in_an_open_position_is_unclear():
    found = await blame(incident())
    twice = next(one for one in found.table.positions if one.lost_because)
    twice.lost_because, twice.open_because = None, "not followed"
    work_backwards(found.table.positions)
    assert found.effect(found.files) == "unclear"
    assert found.effect((("resubmit",), ("resubmit", "resubmit"))) == "unclear"
    found.table.positions[0].after_cut = twice.id
    assert found.files is None


async def test_a_copy_in_which_all_is_well_says_that_nothing_is_left_to_do():
    async def heals(room, names):
        room.state.memory["work"] = False
        room.state.disk["paid"] = 1

    found = await blame(incident(), heals)
    assert found.without(["cache"]) == ((),) and found.effect(((),)) == "stops too early"


async def test_the_report_and_the_file_tell_the_same():
    found = await blame(incident())
    assert "| payout | `resume` | `resubmit` | loses | worker | worker | worker |" in report([found])
    told = json.loads(json.dumps(found.to_dict()))
    assert told["carrier"] == "worker" and len(told["lost"]) == 7


@pytest.mark.skipif(not shutil.which("sh"), reason="needs a shell")
def test_the_kill_command_is_one_a_shell_can_read():
    done = subprocess.run(["sh", "-n", "-c", kill_command(["postgres", "till"])], capture_output=True)
    assert done.returncode == 0, done.stderr


def test_only_a_killed_database_is_waited_for():
    assert "pg_isready" in kill_command(["postgres"]) and "pg_isready" not in kill_command(["till"])
