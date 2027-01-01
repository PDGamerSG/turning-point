"""Learn from a thin description and the grade of a disposable copy."""

import pytest

from turning_point import check
from turning_point.engine import EngineError, Result
from turning_point.engine.fake import FakeEngine, State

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
