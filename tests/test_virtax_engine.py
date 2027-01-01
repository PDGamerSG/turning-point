import pytest

virtax = pytest.importorskip("virtax")

from turning_point.engine.virtax import Tail  # noqa: E402


def test_noisy_output_is_bounded_and_keeps_both_ends():
    tail = Tail(room=10)
    for _ in range(1000):
        tail.add(b"abcdefgh")
    assert len(tail.head) == len(tail.tail) == 10
    text = tail.text()
    assert text.startswith("abcdefghab") and text.endswith("ghabcdefgh")
    assert "7980 bytes left out" in text


def test_short_output_is_whole():
    tail = Tail(room=10)
    tail.add(b"abcdefgh")
    tail.add(b"ijklm")
    assert tail.text() == "abcdefghijklm"


async def test_a_full_worker_is_waited_for_and_other_refusals_are_not(monkeypatch):
    from turning_point.engine import EngineError
    from turning_point.engine import virtax as engine

    async def no_sleep(seconds):
        return None

    monkeypatch.setattr(engine.asyncio, "sleep", no_sleep)
    calls = []

    def start(kind):
        async def call():
            calls.append(kind)
            if len(calls) < 3:
                raise kind(None, "refused")
            return "started"

        return call

    assert await engine.with_room(start(virtax.Exhausted)) == "started"
    calls.clear()
    with pytest.raises(EngineError):
        await engine.with_room(start(virtax.Conflict))
    assert len(calls) == 1


async def test_a_whole_copy_can_be_called_as_its_original_was(monkeypatch):
    from types import SimpleNamespace as Some

    from turning_point.engine import EngineError, Moment, Result
    from turning_point.engine import virtax as engine

    ran = []

    class Copy:
        code = 0

        async def run(self, command, *, user, timeout=20):
            ran.append(command)
            return Result(self.code, "")

        async def close(self):
            ran.append("closed")

    async def new(*_):
        return Copy()

    one = engine.VirtaxEngine(client=object(), same_name=True)
    monkeypatch.setattr(one, "_new", new)
    moment = Moment("p1", "a", handle=(Some(id="p1", disks=[Some(name="boot", disk="d")]), engine.Shape()))
    one.names["p1"] = "back up"
    await one.open(moment, keep="whole")
    assert ran == ["hostname 'back up'"]
    await one.open(moment, keep="files")  # it names itself at boot
    assert len(ran) == 1
    monkeypatch.setattr(Copy, "code", 1)
    with pytest.raises(EngineError):
        await one.open(moment, keep="whole")
    assert ran[-1] == "closed"


@pytest.mark.parametrize("failure", ["EngineError", "CancelledError"])
async def test_a_copy_whose_name_cannot_be_set_gives_its_place_back(monkeypatch, failure):
    import asyncio
    from types import SimpleNamespace as Some

    from turning_point.engine import EngineError, Moment
    from turning_point.engine import virtax as engine

    raised = {"EngineError": EngineError, "CancelledError": asyncio.CancelledError}[failure]
    one = engine.VirtaxEngine(client=object(), same_name=True, at_once=1)
    removed = []

    async def new(*_):
        await one.places.acquire()
        return engine.VirtaxRoom(one, "m1", engine.Shape())

    async def run(*_, **__):
        raise raised("no answer in 40 s")

    async def remove(machine):
        removed.append(machine)

    monkeypatch.setattr(one, "_new", new)
    monkeypatch.setattr(one, "remove_machine", remove)
    monkeypatch.setattr(engine.VirtaxRoom, "run", run)
    moment = Moment("p1", "a", handle=(Some(id="p1", disks=[Some(name="boot", disk="d")]), engine.Shape()))
    one.names["p1"] = "backup"
    with pytest.raises(raised):
        await one.open(moment, keep="whole")
    assert removed == ["m1"] and not one.places.locked()


async def test_the_name_is_asked_before_the_machine_is_held(monkeypatch):
    from turning_point.engine import Result
    from turning_point.engine import virtax as engine

    held = []
    one = engine.VirtaxEngine(client=object(), same_name=True)
    room = engine.VirtaxRoom(one, "m1", engine.Shape())

    async def run(command, *, user, timeout=20):
        assert not held, "a held machine cannot run anything"
        return Result(0, "backup\n" if command == "hostname" else "")

    async def capture(machine, label):
        from types import SimpleNamespace as Some

        return Some(id="p1"), {}

    monkeypatch.setattr(room, "run", run)
    monkeypatch.setattr(one, "capture", capture)
    await room.flush()
    held.append(True)
    await room.save("a")
    assert one.names == {"p1": "backup"}


async def test_only_the_whole_copy_that_asks_keeps_the_clock(monkeypatch):
    from types import SimpleNamespace as Some
    from unittest.mock import AsyncMock

    from turning_point.engine import Moment
    from turning_point.engine import virtax as engine

    create = AsyncMock()
    client = Some(
        machine=Some(create=create), disk=Some(copy=AsyncMock(return_value=Some(id="d2", failed=None)))
    )
    one = engine.VirtaxEngine(client=client, run_id="test")
    monkeypatch.setattr(engine, "arrived", lambda *_: "m")
    moment = Moment("p1", "a", handle=(Some(id="p1", disks=[Some(name="boot", disk="d")]), engine.Shape()))
    await one.open(moment, keep_clock=True)
    await one.open(moment)
    await one.open(moment, keep="files", keep_clock=True)
    plain = {"turning-point-run": "test"}
    assert [call.kwargs["labels"] for call in create.await_args_list] == [
        plain | {"virtax-keep-clock": "true"},
        plain,
        plain,
    ]
    assert all(call.kwargs["labels"] == plain for call in client.disk.copy.await_args_list)
    always = engine.VirtaxEngine(client=client, run_id="test", keep_clock=True)
    await always.open(moment)
    await always.open(moment, keep_clock=False)
    asked = ["virtax-keep-clock" in call.kwargs["labels"] for call in create.await_args_list[-2:]]
    assert asked == [True, False]


@pytest.mark.parametrize(
    ("phase", "toward", "asked"), [("running", "paused", 3), ("stopped", None, 1), ("paused", "running", 1)]
)
async def test_a_resume_is_asked_again_only_while_the_pause_arrives(monkeypatch, phase, toward, asked):
    from types import SimpleNamespace as Some

    from turning_point.engine import EngineError
    from turning_point.engine import virtax as engine

    async def no_sleep(seconds):
        return None

    monkeypatch.setattr(engine.asyncio, "sleep", no_sleep)
    monkeypatch.setattr(engine, "arrived", lambda what, arrival: arrival)
    calls = []

    async def resume(machine, wait):
        calls.append(machine)
        if len(calls) < 3:
            raise virtax.Conflict(virtax.WrongPhase(phase=phase, toward=toward), "in the phase it is in")
        return "running"

    client = Some(machine=Some(resume=resume))
    room = engine.VirtaxRoom(engine.VirtaxEngine(client=client), "m1", engine.Shape())
    if asked == 3:
        await room.go()
    else:
        with pytest.raises(EngineError, match=f"the machine is {phase}"):
            await room.go()
    assert len(calls) == asked


async def test_a_copy_of_the_disk_alone_starts_with_all_that_the_original_was_given(monkeypatch):
    from types import SimpleNamespace as Some

    from turning_point.engine import virtax as engine

    given = {
        "env": {"A": "b"},
        "command": ("app",),
        "args": ("serve",),
        "workdir": "/srv",
        "user": "app",
        "stop_signal": "INT",
        "when_it_ends": "restart",
        "env_from": ("store",),
        "files": ("a key",),
        "services": ("a guest service",),
    }
    point = Some(
        id="p1",
        inside=Some(**given),
        disks=[Some(name="boot", disk="d")],
        shape=Some(memory=1, cpus=1, devices=[]),
    )
    made = {}

    async def capture(*_):
        return point, {}

    async def copied(disk):
        return disk

    async def create(start, **words):
        made.update(words)

    one = engine.VirtaxEngine(client=Some(machine=Some(create=create)))
    monkeypatch.setattr(one, "capture", capture)
    monkeypatch.setattr(one, "copied", copied)
    monkeypatch.setattr(engine, "arrived", lambda *_: "m1")
    await one.open(await one.moment_of("yours"), keep="files")
    assert {name: made.get(name) for name in given} == given


@pytest.mark.parametrize("seconds, expected", [(0.0, (124, "half")), (9.0, (137, "Killed"))])
async def test_a_command_ended_by_the_timeout_of_alpine_ran_out_of_time(seconds, expected):
    """BusyBox's `timeout` ends the command itself, so Virtax tells of a signal and not of code 124."""
    from types import SimpleNamespace as Some

    from turning_point.engine import virtax as engine

    words = [[virtax.Output(bytes=b"half"), virtax.Signalled(signal="TERM")], [virtax.Exited(code=0)]]

    class Call:
        async def __aenter__(self):
            self.words = iter(words.pop(0))
            return self

        async def __aexit__(self, *_): ...
        async def end(self): ...

        def __aiter__(self):
            return self

        async def __anext__(self):
            try:
                return next(self.words)
            except StopIteration:
                raise StopAsyncIteration from None

    async def exec(*_, **__):
        return Call()

    one = engine.VirtaxEngine(client=Some(inside=Some(exec=exec)))
    done = await engine.VirtaxRoom(one, "m1", engine.Shape()).run("slow", timeout=seconds)
    assert done.code == expected[0] and done.output.startswith(expected[1])
