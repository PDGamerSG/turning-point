"""Copies of a group that keep its addresses. The engine for one machine is replaced by a toy."""

import asyncio
import contextlib
import subprocess
from types import SimpleNamespace as Some

import pytest

pytest.importorskip("virtax")

import virtax
from test_group import NAMES, One

from turning_point.check import _yours, incident
from turning_point.engine import EngineError, Moment
from turning_point.engine.apart import FIRST, LAST, PATCHED, ApartEngine, block, caught_up
from turning_point.engine.guard import held
from turning_point.engine.virtax import Shape
from turning_point.learn import _Copies


class Client(One):
    """It also remembers how each network was asked for, and what was done to machines that are not ours."""

    def __init__(self):
        super().__init__()
        self.asked, self.devices, self.done, self.refuse = [], {}, [], None
        self.phases, self.wanted, self.stuck = {}, {}, 0
        self.called_off = self.meddler = None
        self.client.machine = Some(get=self._machine, pause=self._pause, resume=self._resume)
        self.client.cluster, self.rules = Some(version=self._version), 16
        self.build, self.differing = PATCHED, ()

    async def _network(self, labels, range=None, extern=None):
        self.asked.append((range, extern))
        if self.refuse:
            error, self.refuse = self.refuse, None
            raise error
        return await super()._network(labels)

    async def _version(self):
        return Some(rules=self.rules, build=self.build, differing=self.differing)

    async def _machine(self, id):
        phase = self.phases.get(id, "running")
        return Some(id=id, phase=phase, wanted=self.wanted.get(id, phase))

    async def _to(self, id, before, after):
        """As Virtax does it: refused while it is on its way, and once asked for it comes about anyway."""
        now = await self._machine(id)
        if now.phase != now.wanted or now.phase != before:
            raise virtax.Conflict(None, "the machine cannot do this in the phase it is in")
        self.wanted[id] = after

        async def land():
            for _ in range(20):
                await asyncio.sleep(0)
            self.phases[id] = after

        await asyncio.shield(asyncio.ensure_future(land()))

    async def _pause(self, id, wait):
        self.done.append(f"pause {id}")
        if id == self.called_off:
            return "called off"
        await self._to(id, "running", "paused")
        return virtax.Arrived(machine=Some(id=id))

    async def _resume(self, id, wait):
        if self.stuck > 0:
            self.stuck -= 1
            raise virtax.Unavailable(None, "the worker does not answer")
        await self._to(id, "paused", "running")
        self.done.append(f"resume {id}")
        return virtax.Arrived(machine=Some(id=id))

    async def moment_of(self, id):
        self.done.append(f"capture {id}")
        if id == self.meddler:
            self.phases[id] = self.wanted[id] = "running"
        if id == self.broken_save:
            raise EngineError("no point")
        return Moment(f"point-{id}", id, handle=(None, Shape()))

    async def new(self, disk, point, shape, *, devices, keep_clock=None, others=None):
        self.devices[shape.env["ROLE"]] = devices
        room = await self._toy(disk, point, shape)
        return room

    async def _toy(self, disk, point, shape):
        from test_group import Toy

        self.rooms.append(Toy(self, shape.env["ROLE"], point is not None))
        return self.rooms[-1]

    async def copied(self, disk):
        return f"copy of {disk}"


def moment(**nets):
    """Points of two machines. `nets` gives each its (network, address) pairs."""
    parts = {}
    for name, pairs in nets.items():
        devices = [
            virtax.NetDevice(network=network, name=f"eth{at}", address=address, names=(name,))
            for at, (network, address) in enumerate(pairs)
        ]
        disks = [Some(name="boot", disk=f"disk-{name}"), Some(name="data", disk=f"data-{name}")]
        point = Some(id=f"point-{name}", shape=Some(devices=devices), disks=disks)
        shape = Shape(env={"ROLE": name}, blocks=(("data", "/data"),))
        parts[name] = Moment(point.id, name, handle=(point, shape))
    return Moment("all", "all", handle=parts)


BOTH = moment(primary=[("n1", "10.64.0.4")], app=[("n1", "10.64.0.9"), ("n2", "10.64.7.2")])


def test_a_range_holds_every_address_and_none_at_its_edge():
    import ipaddress

    for given in (["10.64.0.4", "10.64.0.9"], ["10.64.0.2"], ["10.64.0.255", "10.64.1.0"], ["10.64.3.7"]):
        found = ipaddress.ip_network(block(given))
        assert all(found[1] < ipaddress.ip_address(one) < found[-1] for one in given), (given, found)


async def test_every_copy_has_the_same_addresses_on_networks_of_its_own():
    one = Client()
    engine = ApartEngine(one, NAMES, at_once=4)
    first = await engine.open(BOTH)
    of_the_first = one.devices
    one.devices = {}
    await engine.open(BOTH, keep=("app",))
    for devices in (of_the_first, one.devices):
        nets = {
            name: [net for net in all if isinstance(net, virtax.NetDevice)] for name, all in devices.items()
        }
        assert [net.address for net in nets["primary"]] == ["10.64.0.4"]
        assert [net.address for net in nets["app"]] == ["10.64.0.9", "10.64.7.2"]
        assert nets["app"][0].network == nets["primary"][0].network != nets["app"][1].network
        assert not any(net.egress for all in nets.values() for net in all)
        assert devices["app"][0].disk == "copy of data-app" and devices["app"][0].mount_at == "/data"
    numbers = [extern.vni for _, extern in one.asked]
    assert len(set(numbers)) == 4 and all(FIRST <= number <= LAST for number in numbers)
    assert {toy.id for toy in one.rooms[2:] if toy.kept} == {"app"}
    await first.close()
    assert len(one.networks) == 2, "a copy takes both of its networks with it"


async def test_a_grade_cancelled_while_waiting_gives_the_place_back():
    one = Client()
    engine = ApartEngine(one, NAMES, at_once=2)
    held = await engine.open(BOTH)
    book = incident({"name": "test", "moves": [], "settled": "quiet", "passes": "grade"}, hide_state=True)
    copies = _Copies(engine, book, rooms=2, max_machines=10, counts={"machines": 0})
    grade = asyncio.create_task(copies.grade((), "{}", BOTH))
    async with asyncio.timeout(2):
        while not copies.opening:
            await asyncio.sleep(0)
    grade.cancel()
    await held.close()
    with pytest.raises(asyncio.CancelledError):
        await grade
    assert copies.counts["machines"] == 2
    assert not engine.places.locked()
    assert not copies.rooms and not one.networks


async def test_waiting_too_long_does_not_take_the_owners_place():
    engine = ApartEngine(Client(), NAMES, at_once=2)
    held = await engine.open(BOTH)
    engine.places.wait_seconds = 0
    with pytest.raises(EngineError, match="no free place"):
        await asyncio.wait_for(engine.open(BOTH), 2)
    assert engine.places.locked() and not engine.places.waiting
    await held.close()
    assert not engine.places.locked()


async def test_a_number_that_is_taken_is_not_the_end():
    one = Client()
    one.refuse = virtax.Conflict(None, "taken")
    await ApartEngine(one, NAMES, at_once=2).open(BOTH)
    assert len(one.asked) == 3


async def test_running_machines_stand_still_together_and_go_on_whatever_happens():
    one = Client()
    engine = ApartEngine(one, NAMES, at_once=2)
    yours = {"primary": "m1", "app": "m2"}
    await engine.moment_of(yours)
    assert one.done == ["pause m1", "pause m2", "capture m1", "capture m2", "resume m1", "resume m2"]
    one.done, one.broken_save = [], "m2"
    with pytest.raises(EngineError):
        await engine.moment_of(yours)
    assert one.done[-2:] == ["resume m1", "resume m2"]
    assert set(one.phases.values()) == {"running"}
    one.done, one.phases, one.wanted = [], {"m2": "paused"}, {}
    with pytest.raises(EngineError, match="app is not simply running"):
        await engine.moment_of(yours)
    assert not one.done, "a machine that somebody holds is left as it is"
    one.phases, one.wanted = {}, {"m2": "paused"}
    with pytest.raises(EngineError, match="app is not simply running"):
        await engine.moment_of(yours)
    assert not one.done, "nor one that somebody is about to hold"


YOURS = {"primary": "m1", "app": "m2"}


@pytest.fixture
def no_wait(monkeypatch):
    slept = asyncio.sleep
    monkeypatch.setattr(asyncio, "sleep", lambda seconds: slept(0))


async def test_nothing_is_paused_or_copied_where_the_numbers_are_a_real_fabric_s(no_wait):
    one = Client()
    one.rules = 15
    engine = ApartEngine(one, NAMES, at_once=2)
    with pytest.raises(EngineError, match="rules 15"):
        await engine.moment_of(YOURS)
    with pytest.raises(EngineError, match="rules 15"):
        await engine.open(moment(primary=[("n", "10.64.0.2")], app=[("n", "10.64.0.3")]))
    assert not one.done and not one.asked


@pytest.mark.parametrize("build, differing", [("d1c2a2fb533ba4f0", ()), (PATCHED, ("worker-2",))])
async def test_rules_16_of_virtax_itself_are_not_taken_for_the_patch(no_wait, build, differing):
    """Since 0.1.29 Virtax has rules 16 of its own. The first build here is that of the released 0.1.29."""
    one = Client()
    one.build, one.differing = build, differing
    engine = ApartEngine(one, NAMES, at_once=2)
    with pytest.raises(EngineError, match="not the patched"):
        await engine.moment_of(YOURS)
    with pytest.raises(EngineError, match="not the patched"):
        await engine.open(moment(primary=[("n", "10.64.0.2")], app=[("n", "10.64.0.3")]))
    assert not one.done and not one.asked


async def test_a_pause_that_was_called_off_gives_no_instant(no_wait):
    one = Client()
    one.called_off = "m2"
    with pytest.raises(EngineError, match="called off"):
        await ApartEngine(one, NAMES, at_once=2).moment_of(YOURS)
    assert not any(step.startswith("capture") for step in one.done)
    assert set(one.phases.values()) == {"running"}


async def test_a_machine_is_asked_to_go_on_until_it_does_and_named_if_it_does_not(no_wait):
    one = Client()
    one.stuck = 5
    await ApartEngine(one, NAMES, at_once=2).moment_of(YOURS)
    assert set(one.phases.values()) == {"running"}
    one.stuck = 1000
    with pytest.raises(EngineError, match=r"STILL PAUSED.*m1, m2"):
        await ApartEngine(one, NAMES, at_once=2).moment_of(YOURS)


@pytest.mark.parametrize("ticks", range(0, 90, 3))
async def test_nobody_s_machines_stay_paused_whenever_and_however_often_we_are_cancelled(ticks):
    """While the pauses are on their way, while they are captured, and while they are resumed."""
    one = Client()
    work = asyncio.ensure_future(ApartEngine(one, NAMES, at_once=2).moment_of(YOURS))
    for _ in range(ticks):
        await asyncio.sleep(0)
    for _ in range(5):
        work.cancel()
        await asyncio.sleep(0)
    with contextlib.suppress(asyncio.CancelledError):
        await work
    assert await rests(one) == {("running", "running")}


async def rests(one):
    return {(now.phase, now.wanted) for now in [await one._machine(id) for id in YOURS.values()]}


@pytest.mark.parametrize(
    ("lines", "left"),
    [
        (["hold m1", "hold m2"], {"m1", "m2"}),
        (["hold m1", "hold m2", "free m2"], {"m1"}),
        (["hold m1", "hold m2", "done "], set()),
        ([], set()),
    ],
)
def test_the_guard_knows_what_is_still_held_when_we_are_killed(lines, left):
    assert held(f"{line}\n" for line in lines) == left


async def test_a_machine_that_somebody_resumed_meanwhile_gives_no_instant():
    one = Client()
    one.meddler = "m1"
    with pytest.raises(EngineError, match="primary was resumed by somebody else"):
        await ApartEngine(one, NAMES, at_once=2).moment_of(YOURS)
    assert await rests(one) == {("running", "running")}


async def test_a_machine_whose_pause_was_refused_is_not_ours_to_resume():
    one = Client()
    pause = one.client.machine.pause

    async def second(id, wait):
        if id == "m2":  # somebody else was quicker
            one.phases[id] = one.wanted[id] = "paused"
        return await pause(id, wait)

    one.client.machine.pause = second
    with pytest.raises(EngineError, match="cannot do this"):
        await ApartEngine(one, NAMES, at_once=2).moment_of(YOURS)
    assert "resume m1" in one.done and "resume m2" not in one.done
    assert one.phases == {"m1": "running", "m2": "paused"}


def test_the_wait_for_quiet_connections_runs_in_any_shell(tmp_path):
    table, questions = tmp_path / "tcp", tmp_path / "udp"
    script = (
        caught_up(["10.64.0.4"])
        .replace("/proc/net/tcp /proc/net/tcp6", str(table))
        .replace("/proc/net/udp /proc/net/udp6", str(questions))
        .replace("-lt 120", "-lt 2")
    )
    questions.write_text("sl local rem st\n")
    line = "0: 0500400A:9C40 {there}:1538 01 00000000:00000001 01:00000014 {again}     0        0 7"
    for there, again, waits in (
        ("0400400A", "00000003", True),
        ("0400400A", "00000000", False),
        ("0100007F", "00000003", False),
    ):
        table.write_text("sl local rem st\n" + line.format(there=there, again=again) + "\n")
        done = subprocess.run(["sh", "-c", f"({script}); echo $?"], capture_output=True, text=True)
        assert done.stdout.strip() == ("1" if waits else "0"), done
    for there, state, waits in (
        ("0100400A:0035", "01", True),  # asked, and not answered
        ("0100400A:0044", "01", False),  # connected to something else
        ("00000000:0000", "07", False),
    ):
        questions.write_text(f"sl local rem st\n172: 0300400A:EB5C {there} {state} 00000000:00000000 00:0\n")
        done = subprocess.run(["sh", "-c", f"({script}); echo $?"], capture_output=True, text=True)
        assert done.stdout.strip() == ("1" if waits else "0"), done


async def test_the_machines_of_a_copy_are_made_together_and_nobody_waits_for_one_that_fails():
    one = Client()
    engine = ApartEngine(one, NAMES, at_once=2)
    made = one.new

    async def slow(disk, point, shape, *, devices, keep_clock=None, others=None):
        if shape.env["ROLE"] == "app":
            for _ in range(20):
                await asyncio.sleep(0)
            one.done.append("app is ready to be made")
            if one.broken_start:
                raise EngineError("no disk")
        await others.wait()
        one.done.append(f"made {shape.env['ROLE']}")
        return await made(disk, point, shape, devices=devices, keep_clock=keep_clock)

    one.new = slow
    given = moment(primary=[("n", "10.64.0.2")], app=[("n", "10.64.0.3")])
    given.handle["app"].handle[1].env["ROLE"] = "app"
    room = await engine.open(given)
    assert one.done[0] == "app is ready to be made" and len(one.done) == 3
    await room.close()
    one.broken_start = True
    with pytest.raises((EngineError, asyncio.BrokenBarrierError)):
        async with asyncio.timeout(5):
            await engine.open(given)
    assert not one.networks


@pytest.mark.parametrize(
    ("given", "machines", "found"),
    [
        ([], None, None),
        (["m1"], None, "m1"),
        (["app=m1", "db=m2"], {"app": {}, "db": {}}, {"app": "m1", "db": "m2"}),
        (["m1", "m2"], None, "more than once"),
        (["app=m1"], {"app": {}, "db": {}}, "each of app, db"),
        (["m1", "db=m2"], {"app": {}, "db": {}}, "each of app, db"),
        (["app=m1", "db=m1"], {"app": {}, "db": {}}, "no two the same"),
        (["app=", "db=m1"], {"app": {}, "db": {}}, "no two the same"),
    ],
)
def test_running_machines_are_named_one_by_one(given, machines, found):
    if isinstance(found, str) and " " in found:
        with pytest.raises(ValueError, match=found):
            _yours(given, machines)
    else:
        assert _yours(given, machines) == found
