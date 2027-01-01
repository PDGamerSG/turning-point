"""Live learning may only capture the originals, even when a state command is supplied."""

import asyncio
from pathlib import Path

import pytest

from turning_point import check, learn
from turning_point.engine import Moment, Result
from turning_point.engine.fake import FakeEngine, State


@pytest.mark.parametrize("group", [False, True])
@pytest.mark.parametrize("see", ["state", "nothing"])
async def test_no_command_even_state_runs_in_an_original(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, group: bool, see: str
) -> None:
    ids = {"app": "a", "db": "b"} if group else "a"
    original = State()
    calls = []

    def shell(state: State, command: str, user: str) -> Result:
        assert state is not original
        assert "arm" not in command
        calls.append(command)
        return Result(0, "{}")

    class Live(FakeEngine):
        async def moment_of(self, machines):
            assert machines == ids
            point = Moment("live", "live", handle=original)
            self.moments[point.id] = point
            return point

        async def start(self, image):
            pytest.fail("must open the captured point")

        def visit(self, machine):
            pytest.fail("no command or state command may run in an original")

        async def close(self):
            assert not self.moments and not self.rooms

    async def connected(args, said):
        assert args.keep_clock
        return Live(lambda _: None, shell)

    monkeypatch.setattr(check, "connected", connected)
    monkeypatch.setattr(check, "_end_politely", lambda: None)
    path = tmp_path / "book.toml"
    path.write_text(
        'name="live"\narm=["arm"]\nmoves=["try"]\nsettled="quiet"\nstate="look"\npasses="grade"\n'
        + ("machines={app={}, db={}}" if group else "")
    )
    args = [str(path), "--extra", "0", "--see", see, "--machine"]
    if group:
        assert await learn.main([*args, "app=a", "--machine", "db=b"]) == 2
        args += ["app=a", "--machine", "db=b", "--own-network"]
    else:
        args.append("a")
    assert await learn.main(args) == 0
    assert {"quiet", "try", "grade"} <= set(calls)
    assert any("look" in command for command in calls) == (see == "state")


async def test_cancel_drops_the_capture_even_if_cancelled_again() -> None:
    dropping, dropped = asyncio.Event(), asyncio.Event()

    class Live:
        async def moment_of(self, machine: str) -> Moment:
            return Moment(machine, "live")

        async def drop(self, point: Moment) -> None:
            dropping.set()
            await asyncio.sleep(0.01)
            dropped.set()

    async def interrupted() -> None:
        async with check.captured(Live(), "a"):
            raise asyncio.CancelledError

    task = asyncio.create_task(interrupted())
    await asyncio.wait_for(dropping.wait(), 2)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert dropped.is_set()
