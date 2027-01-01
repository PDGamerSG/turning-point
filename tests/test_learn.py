"""Learn from a thin description and the grade of a disposable copy."""

import asyncio
import json
import sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from turning_point import check
from turning_point.engine import EngineError, Result
from turning_point.engine.fake import FakeEngine, FakeRoom, State
from turning_point.learn import CUT, Learned, _incident, compare, learn, main
from turning_point.solve import Incident, Position, Solver, Table, work_backwards

FILE = """
name = "toy"
image = "toy"
moves = ["try"]
state = "look"
passes = "grade"
quiet_seconds = 0
"""


async def test_settled_decides_when_to_look_and_its_output_is_private() -> None:
    calls = []

    def shell(state: State, command: str, user: str) -> Result:
        assert user == "root"
        calls.append(command)
        if command == "idle":
            return Result(int(len(calls) < 3), "hidden counter")
        return Result(0, "{}")

    engine = FakeEngine(lambda _: None, shell)
    room = await engine.start("toy")
    try:
        given = check.read(FILE + 'settled = "idle"')
        assert await check.incident(given).state(room) == {}
        assert calls == ["idle", "idle", "idle", "look"]
        calls.clear()
        with pytest.raises(EngineError, match="settled"):
            await check.incident(given | {"settle_seconds": 0}).state(room)
        assert calls == ["idle"]
    finally:
        await room.close()
    with pytest.raises(ValueError, match="settled"):
        check.read(FILE + "settled = 42")


def counter(goal: int, *, cut: bool = False) -> tuple[FakeEngine, Incident]:
    """Only the grade sees the count. A reboot can be required to expose it."""

    def boot(state: State) -> None:
        state.disk.setdefault("count", 0)
        state.memory["booted_at"] = state.disk["count"]

    def shell(state: State, command: str, user: str) -> Result:
        if command == "look":
            return Result(0, "{}")
        if command == "grade":
            n = state.memory["booted_at"] if cut else state.disk["count"]
            state.disk.clear()
            state.memory.clear()
            return Result(int(n < goal), "")
        assert command == "try"
        state.disk["count"] += 1
        return Result(124, "ran out of time")

    return FakeEngine(boot, shell), check.incident(check.read(FILE))


async def solved(engine: FakeEngine, incident: Incident, **options: int) -> Learned:
    result = await learn(engine, incident, **options)
    assert not engine.rooms and not engine.moments
    assert result.certificate["certified"], result.certificate["why_not"]
    assert result.table.machines == result.certificate["machines"] == engine.made
    assert result.table.complete
    n = len(result.table.positions)
    assert result.certificate["states"] == len(result.access) == n
    assert len(result.witnesses) == n * (n - 1) // 2
    return result


async def test_only_a_power_cut_reveals_the_counter_and_it_cannot_win() -> None:
    result = await solved(*counter(1, cut=True))
    first, tried, rebooted = result.table.positions
    assert first.after["try"] == tried.id and tried.after_cut == rebooted.id
    assert first.proven_lost and tried.proven_lost and rebooted.needs_cut and rebooted.passes
    assert result.witnesses[0, 1] == (CUT,)
    assert result.access[2] == ("try", CUT)
    assert Learned.from_dict(json.loads(json.dumps(result.to_dict()))) == result


async def test_only_the_grade_sees_the_win_and_the_grader_destroys_its_copy() -> None:
    engine, incident = counter(1)

    def never(state: dict) -> None:
        pytest.fail("learning must explore every state")

    incident = replace(incident, too_far=never, beyond_repair=never)
    result = await solved(engine, incident, rooms=1)
    assert result.witnesses == {(0, 1): ()}
    assert check.shortest(result.table) == ["try"]
    assert all(not one.state for one in result.table.positions)
    assert result.table.positions[1].after["try"] == 1


@pytest.mark.parametrize("extra", [1, 2])
async def test_one_more_level_of_the_final_test_exposes_a_hidden_fault(extra: int) -> None:
    shallow = await solved(*counter(extra + 1), extra=extra - 1)
    assert shallow.table.positions[0].proven_lost
    found = await solved(*counter(extra + 1), extra=extra)
    assert found.certificate["counterexamples"] > 0
    assert check.shortest(found.table) == ["try"] * (extra + 1)
    assert found.witnesses[0, 1] == ("try",) * extra


@pytest.mark.parametrize("extra", [0, 1, 2, 3])
async def test_learner_is_wrong_when_the_assumed_state_bound_is_violated(extra: int) -> None:
    # Each count up to the goal has a different distance to a pass.
    goal = extra + 2
    result = await solved(*counter(goal), extra=extra)
    assert result.table.positions[0].proven_lost
    assert goal + 1 > result.certificate["states"] + result.certificate["extra"]


async def test_replays_include_the_hidden_prefix_and_a_conflict_stops_learning() -> None:
    tries = 0
    engine, incident = counter(2)
    original = engine.shell

    def disagree(state: State, command: str, user: str) -> Result:
        nonlocal tries
        if command == "try" and state.disk["count"] == 0:
            tries += 1
            state.memory["lucky"] = tries == 1
        if command == "try" and state.disk["count"] == 1 and not state.memory.get("lucky"):
            return Result(0, "")
        return original(state, command, user)

    engine.shell = disagree
    result = await learn(engine, incident, repeats=3)
    assert not result.certificate["certified"] and result.certificate["conflicts"]
    first, second = result.certificate["traces"]
    assert first["word"] == second["word"] == ["try", "try"]
    assert first["observations"][:-1] == second["observations"][:-1]
    assert first["observations"][-1] != second["observations"][-1]
    assert check.verdicts(result.table)[0][1] == "UNKNOWN"
    assert not engine.rooms and not engine.moments


@pytest.mark.parametrize("failure", ["engine", "grade", "settled"])
async def test_unanswered_final_test_is_retried_and_refused(failure: str) -> None:
    engine, _ = counter(2)
    incident = check.incident(check.read(FILE + 'settled = "idle"\nsettle_seconds = 0'))
    original = engine.shell
    failures = 0

    def broken(state: State, command: str, user: str) -> Result:
        nonlocal failures
        if state.disk["count"] == 2:
            if command == "idle" and failure == "engine":
                failures += 1
                raise EngineError("engine lost")
            if (command, failure) in {("grade", "grade"), ("idle", "settled")}:
                failures += 1
                return Result(124, "")
        return Result(0, "") if command == "idle" else original(state, command, user)

    engine.shell = broken
    result = await learn(engine, incident, rooms=1)
    assert not result.certificate["certified"] and not result.table.complete
    assert result.certificate["failed"] == failures >= 3
    why = {"engine": "engine lost", "grade": "no answer", "settled": "settled"}
    assert why[failure] in result.certificate["why_not"][0]
    assert not engine.rooms and not engine.moments


async def test_cancellation_during_a_grade_releases_every_room_and_point() -> None:
    engine, incident = counter(2)
    waiting = asyncio.Event()

    async def wait(room: FakeRoom) -> bool:
        if room.state.disk["count"] == 2:
            waiting.set()
            await asyncio.Future()
        return False

    task = asyncio.create_task(learn(engine, replace(incident, passes=wait)))
    await asyncio.wait_for(waiting.wait(), timeout=3)
    assert engine.rooms and engine.moments
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert not engine.rooms and not engine.moments


async def test_probe_and_limits_never_give_a_partial_verdict() -> None:
    engine, incident = counter(1)
    for result in [
        await learn(engine, replace(incident, probe=incident.state)),
        await learn(engine, incident, max_states=1),
        await learn(engine, incident, max_machines=7),
    ]:
        assert not result.certificate["certified"] and result.certificate["why_not"]
        assert check.verdicts(result.table)[0][1] == "UNKNOWN"
    assert not engine.rooms and not engine.moments


def recorded(kind: str) -> tuple[Table, FakeEngine, Incident]:
    path = Path(__file__).parents[1] / "results" / "incidents" / f"postgres-queue-{kind}.json"
    full = Table.from_dict(json.loads(path.read_text()))

    def boot(state: State) -> None:
        here = state.disk.get("at")
        state.disk["at"] = 0 if here is None else full.positions[here].after_cut

    def shell(state: State, command: str, user: str) -> Result:
        here = full.positions[state.disk["at"]]
        if command == "look":
            return Result(0, json.dumps({k: here.state[k] for k in ("orders", "paid")}))
        if command == "grade":
            return Result(int(not here.passes), "")
        state.disk["at"] = here.after[command]
        return Result(0, "")

    given = check.read(FILE) | {"name": full.name, "moves": full.moves}
    return full, FakeEngine(boot, shell), check.incident(given)


@pytest.mark.parametrize("kind", ["live", "dead"])
async def test_thin_queue_recovers_full_verdicts_and_shortest_repair(kind: str) -> None:
    full, engine, incident = recorded(kind)
    old = await Solver(engine, incident).solve()
    if kind == "dead":
        assert check.verdicts(old)[2][1] == "NO EFFECT"
        assert check.verdicts(full)[2][1] == "DANGER"
    learned = await solved(FakeEngine(engine.boot, engine.shell), incident)
    assert check.verdicts(learned.table) == check.verdicts(full)
    assert check.shortest(learned.table) == check.shortest(full)
    assert learned.certificate["steps_saved"] > 0
    assert learned.certificate["points_kept_at_most"] < 50
    assert compare(learned.table, full) == {
        "verdicts_agree": len(full.moves) * len(full.positions),
        "verdicts_differ": 0,
        "shortest_agree": len(full.positions),
        "shortest_differ": 0,
        "lost_agree": 0,
        "lost_differ": 0,
        "same_future": 0,
    }


@pytest.mark.parametrize(("extra", "code"), [(0, 2), (1, 1)])
async def test_command_line_checks_every_reachable_pair_and_refuses_differences(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], extra: int, code: int
) -> None:
    full, engine, _ = recorded("dead")
    book = tmp_path / "book.toml"
    moves = json.dumps(full.moves)
    book.write_text(FILE.replace('["try"]', moves))
    out = tmp_path / "learned.json"
    reference = tmp_path / "full.json"
    reference.write_text(json.dumps(full.to_dict()))

    async def reach() -> None:
        pass

    def client(shape: dict, **options: object) -> FakeEngine:
        assert shape == {"memory": 256 << 20, "cpus": 2}
        assert options["at_once"] == 4
        return engine

    monkeypatch.setattr(engine, "reach", reach, raising=False)
    monkeypatch.setitem(
        sys.modules, "turning_point.engine.virtax", SimpleNamespace(Shape=dict, VirtaxEngine=client)
    )
    monkeypatch.setattr(check, "_end_politely", lambda: None)
    args = ["learn", str(book), "--memory", "256", "--cpus", "2", "--rooms", "4", "--see", "nothing"]
    args += ["--extra", str(extra), "--out", str(out), "--compare", str(reference)]
    monkeypatch.setattr(sys, "argv", args)
    assert await main() == code
    printed = capsys.readouterr().out
    result = Learned.from_dict(json.loads(out.read_text()))
    assert all(p.state == {} for p in result.table.positions)
    assert "agree" in printed and "differ" in printed
    if code == 1:
        assert result.certificate["certified"] and "21 agree, 0 differ" in printed
        assert "DANGER" in printed and "These two look the same" in printed and "commit prepared" in printed
        assert "deterministic" in printed and "cannot prove" in printed
    else:
        assert not result.certificate["certified"] and "No certified answer" in printed
        assert result.certificate["comparison"]["shortest_differ"] > 0
        assert "NO EFFECT" not in printed
        assert not result.table.complete
        assert all(label == "UNKNOWN" for _, label, _ in check.verdicts(result.table))
        assert not check.shortest(result.table)


async def test_json_boolean_and_number_are_different_observations() -> None:
    engine, incident = counter(100)

    async def look(room: FakeRoom) -> dict:
        return {"value": False if room.state.disk["count"] else 0}

    result = await solved(engine, replace(incident, state=look), extra=0)
    assert result.witnesses == {(0, 1): ()}
    assert result.table.positions[1].state["value"] is False


async def test_the_start_is_observed_in_independent_copies() -> None:
    engine, incident = counter(1)

    async def look(room: FakeRoom) -> dict:
        return {"room": room.id}

    result = await learn(engine, replace(incident, state=look))
    assert not result.certificate["certified"]
    assert [trace["word"] for trace in result.certificate["traces"]] == [[], []]
    assert not engine.rooms and not engine.moments


def test_a_state_the_author_calls_beyond_repair_is_compared_by_that_claim_alone():
    def table(lost: bool) -> Table:
        learned = Table("toy", ["a"], [Position(0, {}, 0, False), Position(1, {}, 1, False)])
        learned.positions[0].after, learned.positions[0].after_cut = {"a": 1}, 0
        learned.positions[1].after, learned.positions[1].after_cut = {"a": 1 if lost else 2}, 1
        learned.positions.append(Position(2, {}, 2, True, after={"a": 2}, after_cut=2))
        work_backwards(learned.positions)
        return learned

    full = Table("toy", ["a"], [Position(0, {}, 0, False), Position(1, {}, 1, False, "paid twice")])
    full.positions[0].after, full.positions[0].after_cut = {"a": 1}, 0
    work_backwards(full.positions)
    assert compare(table(True), full)["lost_agree"] == 1
    answer = compare(table(False), full)
    assert (answer["lost_agree"], answer["lost_differ"]) == (0, 1)


def test_a_change_without_consequence_is_counted_apart():
    full = Table("toy", ["a", "b"], [Position(0, {"dust": 0}, 0, False), Position(1, {"dust": 1}, 1, False)])
    full.positions.append(Position(2, {}, 1, True, after={"a": 2, "b": 2}, after_cut=2))
    for one in full.positions[:2]:
        one.after, one.after_cut = {"a": 1, "b": 2}, one.id
    learned = Table("toy", ["a", "b"], [Position(0, {}, 0, False, after={"a": 0, "b": 1}, after_cut=0)])
    learned.positions.append(Position(1, {}, 1, True, after={"a": 1, "b": 1}, after_cut=1))
    work_backwards(full.positions)
    work_backwards(learned.positions)
    answer = compare(learned, full)
    assert answer["same_future"] == 1 and not answer["verdicts_differ"] and not answer["shortest_differ"]


def test_seeing_nothing_hides_the_probe_too():
    said = {"name": "toy", "image": "toy", "moves": ["a"], "state": "look", "passes": "p", "probe": "x"}
    assert _incident(said, "state").probe is not None
    assert _incident(said, "nothing").probe is None
