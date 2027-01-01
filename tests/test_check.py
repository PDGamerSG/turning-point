import json
from pathlib import Path

import pytest

from turning_point.check import incident, read, report, shortest, verdicts
from turning_point.engine import EngineError, Result
from turning_point.engine.fake import FakeEngine
from turning_point.solve import Position, Solver, Table, work_backwards

FILE = """
name = "payout"
image = "toy"
arm = ["arm"]
moves = ["resume", "resubmit", "look twice"]
state = "state"
passes = "solved"
quiet_seconds = 0
"""


def boot(state):
    state.memory["work"] = "none"
    state.disk.setdefault("paid", 0)


def shell(state, command, user):
    work, paid = state.memory["work"], state.disk["paid"]
    if command == "arm":
        state.memory["work"] = "paused"
    elif command == "resume" and work == "paused":
        state.memory["work"], state.disk["paid"] = "none", paid + 1
    elif command == "resubmit":
        state.memory["work"], state.disk["paid"] = "none", paid + 1 + (work == "paused")
    elif command == "state":
        lost = {"beyond_repair": "paid twice"} if paid > 1 else {}
        return Result(0, json.dumps({"work": work, "paid": paid} | lost))
    elif command == "solved":
        return Result(0 if (work, paid) == ("none", 1) else 1, "")
    return Result(0, "")


async def solved(moment=None, engine=None):
    engine = engine or FakeEngine(boot, shell)
    return await Solver(engine, incident(read(FILE), moment)).solve(audits=3)


async def test_every_command_gets_its_verdict():
    table = await solved()
    assert [(move, word) for move, word, _ in verdicts(table)] == [
        ("resume", "SAFE"),
        ("resubmit", "DANGER"),
        ("look twice", "NO EFFECT"),
    ]
    assert shortest(table) == ["resume"]
    text = report(table)
    assert "these commands cannot undo it: paid twice" in text and "Shortest way out: resume" in text
    assert "copy of the disk alone would recommend: resubmit. DANGER" in text


async def test_a_running_machine_is_copied_and_left_alone():
    engine = FakeEngine(boot, shell)
    mine = await engine.start("toy")
    await mine.run("arm")
    moment = await mine.save("mine")
    table = await solved(moment, engine)
    assert dict((move, word) for move, word, _ in verdicts(table))["resubmit"] == "DANGER"
    assert json.loads((await mine.run("state")).output) == {"work": "paused", "paid": 0}
    assert list(engine.rooms) == [mine.id]


async def test_a_long_command_is_shown_by_its_name():
    named = FILE.replace('"resubmit"', '{ say = "pay again", run = "resubmit" }')
    said = read(named)
    table = await Solver(FakeEngine(boot, shell), incident(said)).solve()
    text = report(table, said["names"])
    assert "DANGER    pay again" in text and "would recommend: pay again. DANGER" in text
    with pytest.raises(ValueError, match="say"):
        read(FILE.replace('"resubmit"', '{ run = "resubmit" }'))


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (('name = "payout"', ""), "no name"),
        (('moves = ["resume"', 'moves = ["resume", "resume"'), "none twice"),
        (('passes = "solved"', 'passes = "solved"\nmovez = 1'), "unknown entries: movez"),
        (('arm = ["arm"]', "arm = [1]"), "arm must be a list of commands"),
        (('state = "state"', "state = 3"), "state has the wrong type"),
    ],
)
def test_a_wrong_file_is_explained(change, message):
    with pytest.raises(ValueError, match=message):
        read(FILE.replace(*change))


async def test_a_state_that_never_rests_or_is_no_json_is_no_answer():
    ticks = iter(range(10_000))

    def restless(state, command, user):
        return Result(0, json.dumps({"tick": next(ticks)}))

    hurried = read(FILE + "settle_seconds = 0\n")
    with pytest.raises(EngineError, match="still changing"):
        await Solver(FakeEngine(boot, restless), incident(hurried)).solve()
    with pytest.raises(EngineError, match="did not print JSON"):
        await Solver(FakeEngine(boot, lambda *_: Result(0, "hello")), incident(hurried)).solve()


HEALING = """
name = "cache warms up"
image = "toy"
arm = ["arm"]
moves = ["restart"]
state = "state"
passes = "solved"
quiet_seconds = 0
"""


def healing(state, command, user):
    """Only time helps: it takes 30 s, and every restart begins anew."""
    clock = state.memory.setdefault("waited", 0)
    if command.startswith("sleep "):
        state.memory["waited"] = min(30, clock + int(command.split()[1]))
    elif command == "restart":
        state.memory["waited"] = 0
    elif command == "state":
        return Result(0, json.dumps({"waited": clock}))
    elif command == "solved":
        return Result(0 if clock == 30 else 1, "")
    return Result(0, "")


async def test_an_incident_that_heals_by_itself_is_not_called_lost():
    def start(state):
        state.memory["waited"] = 0

    without = await Solver(FakeEngine(start, healing), incident(read(HEALING))).solve()
    assert without.positions[0].proven_lost  # with the commands listed, and nobody waiting
    patient = await Solver(
        FakeEngine(start, healing), incident(read(HEALING + "wait_seconds = 15\n"))
    ).solve()
    assert patient.positions[0].wins_in == 2 and shortest(patient) == ["sleep 15", "sleep 15"]


def test_a_trap_is_told_as_a_trap():
    """Advice that loses nothing by itself, but turns the right command into the one that does."""
    places = [Position(n, {"at": n}, 0) for n in range(5)]
    start, solved, line, lost, cut = places
    solved.passes, lost.lost_because = True, "booked twice"
    start.after, start.after_cut = {"end console": 1, "run again": 2}, 4
    line.after = {"end console": 3, "restart": 1}
    cut.after = {"run again": 1}
    work_backwards(places)
    text = report(Table("batch", ["end console", "run again", "restart"], places))
    assert "would recommend: run again. Here it solves nothing: 1 more needed" in text
    assert "A trap: after it, these commands cannot undo end console any more." in text


def test_advice_that_leads_to_an_open_position_is_told_as_unknown():
    places = [Position(n, {"at": n}, 0) for n in range(4)]
    start, solved, far, cut = places
    solved.passes, far.open_because = True, "not followed"
    start.after, start.after_cut, cut.after = {"a": 1, "b": 2}, 3, {"b": 1}
    work_backwards(places)
    text = report(Table("open", ["a", "b"], places))
    assert "would recommend: b. Here it was not followed to the end, so we do not know." in text


def test_the_workflow_of_the_incidents_shows_a_run_without_an_answer():
    """It once ignored the exit code, and a run with ten undecided positions was green."""
    text = (Path(__file__).parent.parent / ".github" / "workflows" / "incidents.yml").read_text()
    assert "--strict" in text and "|| true" not in text and 'exit "$code"' in text


@pytest.mark.parametrize("code", [124, 126, 127, 137])
async def test_a_grader_that_gave_no_answer_leaves_the_position_open(code):
    """It timed out, could not be run or was killed. That is no verdict on the machine."""

    def broken(state, command, user):
        return Result(code, "") if command == "solved" else shell(state, command, user)

    table = await Solver(FakeEngine(boot, broken), incident(read(FILE))).solve(audits=3)
    start = table.positions[0]
    assert start.passes is None and not start.proven_lost and "grading" in start.open_because
    assert f"({code})" in start.open_because
    assert {word for _, word, _ in verdicts(table)} == {"UNKNOWN"}


@pytest.mark.parametrize("code", [1, 2, 3, 255])
async def test_any_other_exit_code_of_the_grader_means_not_solved(code):
    def strict(state, command, user):
        done = shell(state, command, user)
        return Result(code, "") if command == "solved" and done.code else done

    table = await Solver(FakeEngine(boot, strict), incident(read(FILE))).solve()
    assert table.positions[0].passes is False and shortest(table) == ["resume"]


async def test_a_grader_that_fails_once_is_asked_again():
    failures = iter([124])

    def slow(state, command, user):
        if command == "solved" and (code := next(failures, 0)):
            return Result(code, "")
        return shell(state, command, user)

    table = await Solver(FakeEngine(boot, slow), incident(read(FILE))).solve()
    assert table.positions[0].passes is False and table.positions[0].wins_in == 1


async def test_settled_decides_when_to_read_even_if_the_state_would_always_look_the_same() -> None:
    calls = []

    def busy(state, command, user):
        calls.append((command, user))
        if command == "idle":
            return Result(int(len(calls) < 3), "private session details")
        return Result(0, '{"orders": 436}')

    room = await FakeEngine(boot, busy).start("toy")
    given = read(FILE + 'settled = "idle"\n')
    assert await incident(given).state(room) == {"orders": 436}
    assert calls == [("idle", "root")] * 3 + [("state", "root")]
    calls.clear()
    with pytest.raises(EngineError, match="never settled") as error:
        await incident(given | {"settle_seconds": 0}).state(room)
    assert calls == [("idle", "root")]
    assert "private" not in str(error.value)
    with pytest.raises(ValueError, match="settled has the wrong type"):
        read(FILE + "settled = 1\n")
