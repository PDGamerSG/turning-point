import pytest

from turning_point.engine import EngineError, Result
from turning_point.engine.fake import FakeEngine


def boot(state):
    state.memory["queue"] = []


def shell(state, command, user):
    if command == "add":
        state.memory["queue"].append(1)
        state.disk["log"] = state.disk.get("log", 0) + 1
    return Result(0, f"queue={len(state.memory['queue'])} log={state.disk.get('log', 0)}")


async def test_a_whole_copy_keeps_memory_and_a_files_copy_does_not():
    engine = FakeEngine(boot, shell)
    room = await engine.start("any")
    await room.run("add")
    moment = await room.save("one")
    await room.run("add")
    whole = await engine.open(moment)
    files = await engine.open(moment, keep="files")
    assert (await whole.run("look")).output == "queue=1 log=1"
    assert (await files.run("look")).output == "queue=0 log=1"
    assert (await room.run("look")).output == "queue=2 log=2"


async def test_held_and_dropped_things_are_refused():
    engine = FakeEngine(boot, shell)
    room = await engine.start("any")
    await room.hold()
    with pytest.raises(EngineError):
        await room.run("look")
    moment = await room.save("held")
    await engine.drop(moment)
    with pytest.raises(EngineError):
        await engine.open(moment)
