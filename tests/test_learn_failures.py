"""A rejected observation must never become a verdict."""

import asyncio
from dataclasses import replace

import pytest

from turning_point import check
from turning_point.engine import EngineError, Keep, Moment, Result
from turning_point.engine.fake import FakeEngine, FakeRoom, State
from turning_point.learn import learn


def guest() -> tuple[FakeEngine, check.Incident]:
    def shell(state: State, command: str, user: str) -> Result:
        if command == "try":
            state.disk["done"] = True
        return Result(0, "{}")

    return FakeEngine(lambda _: None, shell), check.incident(
        {"name": "test", "moves": ["try"], "state": "look", "passes": "grade", "quiet_seconds": 0}
    )


async def test_a_grading_copy_can_change_after_a_move(monkeypatch: pytest.MonkeyPatch) -> None:
    engine, incident = guest()
    original = engine.open

    async def changed(point: Moment, *, keep: Keep = "whole") -> FakeRoom:
        room = await original(point, keep=keep)
        if keep == "whole" and room.state.disk.get("done"):
            room.state.memory["expired"] = True
        return room

    async def look(room: FakeRoom) -> dict[str, bool]:
        return {"expired": room.state.memory.get("expired", False)}

    async def grade(room: FakeRoom) -> bool:
        return room.state.memory.get("expired", False)

    monkeypatch.setattr(engine, "open", changed)
    result = await learn(engine, replace(incident, state=look, passes=grade))
    assert not result.certificate["certified"], "mixed the saved description with a different copy's grade"
    assert "expired" in result.certificate["why_not"][0]
    left, right = result.certificate["traces"]
    assert left["word"] == right["word"] == ["try"]
    assert left["observations"][-1]["state"] != right["observations"][-1]["state"]
    assert not engine.moments and not engine.rooms


async def test_count_only_machines_that_opened(monkeypatch: pytest.MonkeyPatch) -> None:
    engine, incident = guest()
    original = engine.open
    failed = False

    async def sometimes(point: Moment, *, keep: Keep = "whole") -> FakeRoom:
        nonlocal failed
        if not failed:
            failed = True
            raise TimeoutError("no room")
        return await original(point, keep=keep)

    monkeypatch.setattr(engine, "open", sometimes)
    result = await learn(engine, incident)
    assert result.certificate["certified"] and result.certificate["failed"] == 1
    assert result.table.machines == engine.made


async def test_a_timeout_dropping_a_point_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    engine, incident = guest()
    original = engine.drop
    failures = 0

    async def stuck(point: Moment) -> None:
        nonlocal failures
        if failures < 3:
            failures += 1
            raise TimeoutError("cannot drop")
        await original(point)

    monkeypatch.setattr(engine, "drop", stuck)
    result = await learn(engine, incident, rooms=1)
    assert not result.certificate["certified"]
    assert "cannot drop" in result.certificate["why_not"][0]
    assert not engine.moments and not engine.rooms


async def test_close_failure_must_not_erase_a_conflicting_grade(monkeypatch: pytest.MonkeyPatch) -> None:
    engine, incident = guest()
    original = FakeRoom.close
    grades = 0

    async def grade(room: FakeRoom) -> bool:
        nonlocal grades
        grades += 1
        room.state.memory["first"] = grades == 1
        return grades == 1

    async def slow(room: FakeRoom) -> None:
        if room.state.memory.pop("first", False):
            raise EngineError("close failed")
        await original(room)

    monkeypatch.setattr(FakeRoom, "close", slow)
    result = await learn(engine, replace(incident, passes=grade), rooms=1)
    assert not result.certificate["certified"], "lost the only passing answer on close"
    assert result.certificate["conflicts"] == 1
    assert not engine.moments and not engine.rooms


@pytest.mark.parametrize("operation", ["open", "save", "drop"])
async def test_interrupt_while_owning_a_new_copy_or_point(
    operation: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    engine, incident = guest()
    waiting, release = asyncio.Event(), asyncio.Event()
    owner = FakeRoom if operation == "save" else engine
    original = getattr(owner, operation)

    async def pause(*args, **kwargs):
        result = await original(*args, **kwargs)
        if not waiting.is_set():
            waiting.set()
            await release.wait()
        return result

    monkeypatch.setattr(owner, operation, pause)
    task = asyncio.create_task(learn(engine, incident))
    await asyncio.wait_for(waiting.wait(), 2)
    task.cancel()
    await asyncio.sleep(0)
    release.set()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(task, 2)
    assert not engine.moments and not engine.rooms


async def test_a_point_can_expire_between_its_grade_and_its_next_use(monkeypatch: pytest.MonkeyPatch) -> None:
    engine, incident = guest()
    original = engine.open
    opened = 0

    async def aged(point: Moment, *, keep: Keep = "whole") -> FakeRoom:
        nonlocal opened
        room = await original(point, keep=keep)
        if keep == "whole":
            opened += 1
            room.state.memory["expired"] = opened > 2 and point.id == "moment-1"
        return room

    async def look(room: FakeRoom) -> dict[str, bool]:
        return {"expired": room.state.memory.get("expired", False)}

    async def command(room: FakeRoom, move: str, **kwargs: object) -> Result:
        # An expired session ignores the command and reconnects. Afterwards the difference is invisible.
        if not room.state.memory.pop("expired", False):
            room.state.disk["done"] = True
        return Result(0, "")

    async def grade(room: FakeRoom) -> bool:
        return room.state.disk.get("done", False)

    monkeypatch.setattr(engine, "open", aged)
    monkeypatch.setattr(FakeRoom, "run", command)
    result = await learn(engine, replace(incident, state=look, passes=grade))
    assert not result.certificate["certified"], "the command erased evidence that the copy had changed"
    assert "expired" in result.certificate["why_not"][0]
    assert not engine.moments and not engine.rooms


async def test_an_unfinished_table_does_not_claim_coverage() -> None:
    result = await learn(*guest(), max_machines=1)
    assert not result.certificate["certified"]
    assert "every sequence" not in result.certificate["condition"]
