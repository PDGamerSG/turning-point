"""Several machines as one room. The engine for one machine is replaced by a toy."""

from types import SimpleNamespace as Some

import pytest

pytest.importorskip("virtax")

import virtax

from turning_point.check import incident, read
from turning_point.engine import EngineError, Moment, Result
from turning_point.engine.group import GroupEngine, GroupRoom, addressed, joining
from turning_point.engine.virtax import Shape

NAMES = {"primary": {"ROLE": "primary"}, "app": {"ROLE": "app"}}


class Toy:
    """One machine of the toy. It writes down what happens to it."""

    def __init__(self, one, name, kept):
        self.one, self.id, self.kept, self.code = one, name, kept, 0
        self.ran, self.held = [], False

    async def run(self, command, *, user="ops", timeout=20):
        self.ran.append(command)
        return Result(self.code, f"{self.id} did it")

    async def flush(self): ...

    async def go(self):
        self.held = False

    async def hold(self):
        self.held = True

    async def save(self, label):
        assert all(room.held for room in self.one.rooms), "a machine was captured while another still ran"
        if self.id == self.one.broken_save:
            raise EngineError("no point")
        point = Some(id=f"point-{self.id}", disks=[Some(name="boot", disk=f"disk-{self.id}")])
        return Moment(point.id, label, {"ready": 0.1}, handle=(point, Shape(env={"ROLE": self.id})))

    async def close(self):
        self.one.closed.append(self.id)


class One:
    """The engine for one machine."""

    def __init__(self):
        self.shape, self.labels, self.names = Shape(memory=1, env={"A": "b"}), {}, {}
        self.rooms, self.closed, self.dropped, self.networks, self.shapes = [], [], [], [], {}
        self.broken_start = self.broken_save = None
        self.clocks = []
        self.client = Some(network=Some(create=self._network), machine=Some(get=self._get))

    async def _network(self, labels):
        self.networks.append(f"net-{len(self.networks)}")
        return Some(id=self.networks[-1])

    async def _get(self, id):
        address = f"10.64.0.{[room.id for room in self.rooms].index(id) + 1}"
        return Some(id=id, shape=Some(devices=[virtax.NetDevice(network="n", address=address)]))

    async def image(self, image):
        return "disk"

    async def new(self, disk, point, shape, *, devices, keep_clock=None):
        self.clocks.append(keep_clock)
        name = shape.env["ROLE"]
        if name == self.broken_start:
            raise EngineError("no room")
        assert [net.network for net in devices] == self.networks[-1:] and not devices[0].egress
        self.shapes[name] = shape
        self.rooms.append(Toy(self, name, point is not None))
        return self.rooms[-1]

    async def drop(self, moment):
        self.dropped.append(moment.id)

    async def remove_network(self, network):
        self.networks.remove(network)


async def saved(one, engine):
    room = await engine.start("image")
    await room.hold()
    moment = await room.save("a")
    one.rooms.clear()
    return room, moment


def test_a_command_names_its_machine_and_a_colon_alone_is_no_name():
    assert addressed("app: restart", NAMES) == ("app", "restart")
    assert addressed("psql -c 'select 1::int'", NAMES) == (None, "psql -c 'select 1::int'")


def test_the_inner_addresses_are_the_same_in_every_copy_and_only_the_way_there_changes():
    first = joining("app", {"primary": "10.64.0.4", "app": "10.64.0.5"}).splitlines()
    copy = joining("app", {"primary": "10.64.0.8", "app": "10.64.0.9"}).splitlines()
    changed = [(one, other) for one, other in zip(first, copy, strict=True) if one != other]
    assert changed == [
        (
            "bridge fdb replace 02:54:50:00:00:01 dev tp0 dst 10.64.0.4",
            "bridge fdb replace 02:54:50:00:00:01 dev tp0 dst 10.64.0.8",
        )
    ]


async def test_each_machine_gets_its_own_part():
    one = One()
    room = await GroupEngine(one, NAMES, at_once=4).start("image")
    assert one.shapes["app"].env == {"A": "b", "ROLE": "app"}
    for toy in one.rooms:
        toy.ran.clear()
    assert (await room.run("app: restart")).output == "app did it"
    assert [toy.ran for toy in one.rooms if toy.id == "primary"] == [[]]
    room.rooms["app"].code = 3
    all_of_them = await room.run("sleep 1")
    assert all_of_them.code == 3
    assert all_of_them.output == "[primary] primary did it\n[app] app did it"


async def test_a_copy_keeps_the_memory_of_the_machines_that_are_named():
    one = One()
    engine = GroupEngine(one, NAMES, at_once=4)
    room, moment = await saved(one, engine)
    await room.close()
    for keep, wanted in {"whole": {"primary", "app"}, "files": set(), ("app",): {"app"}}.items():
        one.rooms.clear()
        copy = await engine.open(moment, keep=keep)
        assert {toy.id for toy in one.rooms if toy.kept} == wanted
        await copy.close()
    with pytest.raises(EngineError, match="ap"):
        await engine.open(moment, keep=("ap",))


async def test_no_copy_runs_before_all_of_them_are_there_and_then_each_gets_its_own_name():
    one = One()
    engine = GroupEngine(one, NAMES, at_once=2)
    room, moment = await saved(one, engine)
    await room.close()
    one.names["point-app"] = "shop 1"
    asked = one._get

    async def get(id):
        assert len(one.rooms) == 2 and all(toy.held and not toy.ran for toy in one.rooms)
        return await asked(id)

    one.client.machine.get = get
    await engine.open(moment)
    assert not any(toy.held for toy in one.rooms)
    named = {toy.id: [command for command in toy.ran if command.startswith("hostname")] for toy in one.rooms}
    assert named == {"primary": [], "app": ["hostname 'shop 1'"]}


async def test_a_whole_group_can_keep_the_clock():
    one = One()
    engine = GroupEngine(one, NAMES, at_once=4)
    room, moment = await saved(one, engine)
    await room.close()
    one.clocks.clear()
    await engine.open(moment, keep_clock=True)
    await engine.open(moment)
    assert one.clocks == [True, True, None, None]


def test_a_group_that_can_never_get_all_its_places_is_refused():
    with pytest.raises(EngineError, match="places"):
        GroupEngine(One(), NAMES, at_once=1)


async def test_a_group_that_cannot_be_made_leaves_nothing_behind():
    one = One()
    engine = GroupEngine(one, NAMES, at_once=2)
    one.broken_start = "app"
    with pytest.raises(EngineError):
        await engine.start("image")
    assert one.closed == ["primary"] and not one.networks
    one.broken_start = None
    room = await engine.start("image")  # its place is free again
    await room.close()
    await room.close()
    assert not one.networks


async def test_points_of_a_group_that_could_not_be_saved_whole_are_dropped():
    one = One()
    room = await GroupEngine(one, NAMES, at_once=2).start("image")
    one.broken_save = "app"
    await room.hold()
    with pytest.raises(EngineError):
        await room.save("a")
    assert one.dropped == ["point-primary"]


async def test_the_state_of_a_group_has_a_part_for_each_and_one_part_can_give_it_up():
    given = read("""
name = "two"
image = "toy"
machines = { primary = { ROLE = "primary" }, app = { ROLE = "app" } }
moves = ["app: restart"]
state = "state"
passes = "app: solved"
quiet_seconds = 0
""")
    broken = incident(given)

    class Part(Toy):
        async def run(self, command, *, user="ops", timeout=20):
            return Result(0, f'{{"who": "{self.id}"}}')

    one = One()
    room = GroupRoom(None, {name: Part(one, name, True) for name in NAMES}, "")
    assert await broken.state(room) == {"primary": {"who": "primary"}, "app": {"who": "app"}}
    assert broken.beyond_repair({"primary": {}, "app": {"beyond_repair": "paid twice"}}) == "paid twice"
    assert broken.beyond_repair({"primary": {}, "app": {"beyond_repair": None}}) is None


@pytest.mark.parametrize(
    ("machines", "move", "message"),
    [
        ('{ app = "app" }', "app: a", "environment"),
        ("{ app = { PORT = 1 } }", "app: a", "environment"),
        ("{}", "app: a", "environment"),
        ('{ "db:1" = {} }', "db:1: a", "small letters"),
        ("{ app = {} }", "ap: restart", "no machine is called 'ap'"),
        ("{ app = {} }", " app: restart", "no machine is called 'app'"),
    ],
)
def test_a_mistyped_machine_is_not_taken_for_all_of_them(machines, move, message):
    with pytest.raises(ValueError, match=message):
        read(f'name = "a"\nmoves = ["{move}"]\nstate = "c"\npasses = "app: d"\nmachines = {machines}')


async def test_one_failed_grade_does_not_hide_another_machines_timeout() -> None:
    one = One()
    room = await GroupEngine(one, NAMES, at_once=2).start("test")
    room.rooms["primary"].code = 1
    room.rooms["app"].code = 124
    broken = incident({"name": "group", "machines": NAMES, "moves": ["try"], "passes": "grade"})
    with pytest.raises(EngineError, match="no answer"):
        await broken.passes(room)


async def test_a_group_cannot_silently_lose_its_saved_name(monkeypatch: pytest.MonkeyPatch) -> None:
    one = One()
    engine = GroupEngine(one, NAMES, at_once=2)
    room, moment = await saved(one, engine)
    await room.close()
    one.names["point-app"] = "shop"
    original = Toy.run

    async def fail_name(self: Toy, command: str, **kwargs: object) -> Result:
        if command == "hostname shop":
            return Result(124, "timed out")
        return await original(self, command, **kwargs)

    monkeypatch.setattr(Toy, "run", fail_name)
    with pytest.raises(EngineError, match="shop"):
        await engine.open(moment)
    assert not one.networks
