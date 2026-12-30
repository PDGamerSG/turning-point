"""Keys, moves and lost states. The first part needs no machine, the second runs with -m docker."""

from __future__ import annotations

import json

import pytest
from test_problems_in_docker import IMAGE, have_image

from turning_point.engine.docker import DockerEngine
from turning_point.problems import (
    FAMILIES,
    actions,
    arm,
    beyond_repair,
    grade,
    make,
    moves,
    settle,
    state_key,
)


def key_with(arrived: list[dict]) -> dict:
    return {"services": {}, "rows": {}, "arrived": arrived}


@pytest.mark.parametrize("family", FAMILIES)
def test_moves_hold_both_ways_and_no_looks(family):
    for seed in range(20):
        problem = make(family, seed)
        found = moves(problem)
        assert len(set(found)) == len(found)
        assert 6 <= len(found) <= 20
        for commands in actions(problem).values():
            assert set(commands) <= set(found)
        assert not [
            move for move in found if {"list", "status", "logs", "show", "received"} & set(move.split())
        ]


def test_export_is_lost_only_by_what_has_arrived():
    problem = make("export_job", 0)
    files = [dict(file) for file in problem.spec["truth"]["files"]]
    assert beyond_repair(problem, key_with([])) is None
    assert beyond_repair(problem, key_with([file | {"times": 1} for file in files])) is None
    assert "more than once" in beyond_repair(problem, key_with([files[0] | {"times": 2}]))
    assert "wrong content" in beyond_repair(problem, key_with([files[0] | {"times": 1, "cents": 1}]))
    assert "nobody ordered" in beyond_repair(
        problem, key_with([{"id": 1, "rows": 1, "cents": 1, "times": 1}])
    )


def test_a_gap_in_the_records_is_lost_unless_the_forwarder_still_holds_it():
    problem = make("unsent_buffer", 0)
    records = [record | {"times": 1} for record in problem.spec["truth"]["records"]]
    assert beyond_repair(problem, key_with(records)) is None
    assert beyond_repair(problem, key_with(records[:-3])) is None
    holey = key_with(records[:-3] + records[-1:])
    assert "missing" in beyond_repair(problem, holey)
    holey["services"] = {"relay": {"held": problem.spec["truth"]["records"][-3:-1]}}
    assert beyond_repair(problem, holey) is None


def test_held_lock_is_lost_by_prices_and_by_stock_that_never_arrived():
    problem = make("held_lock", 0)
    truth = problem.spec["truth"]
    items = [{"sku": s, "price": truth["prices"][s], "stock": n} for s, n in truth["stock"].items()]
    ordered = truth["probe"]["sku"]

    def key(items: list[dict], **order) -> dict:
        orders = [
            {"id": 1, "sku": ordered, "qty": 2, "state": "done", "price": truth["prices"][ordered]} | order
        ]
        return {"services": {}, "arrived": [], "rows": {"items": items, "orders": orders}}

    assert beyond_repair(problem, key(items)) is None
    assert beyond_repair(problem, key([item | {"stock": item["stock"] - 5} for item in items])) is None
    more = [item | {"stock": item["stock"] + 2 * (item["sku"] == ordered)} for item in items]
    assert beyond_repair(problem, key(more, state="new", price=None)) is None
    assert "in stock" in beyond_repair(problem, key(more))
    assert "wrong price" in beyond_repair(problem, key(items, price=1))
    assert "saved" in beyond_repair(problem, key([item | {"price": 1} for item in items]))


def test_a_good_job_is_lost_when_it_is_nowhere():
    problem = make("poison_job", 0)
    jobs = problem.spec["truth"]["jobs"]
    arrived, waiting = [job | {"times": 1} for job in jobs[:-2]], jobs[-2:]

    def key(arrived: list[dict], waiting: list[dict]) -> dict:
        return key_with(arrived) | {"services": {"line": {"runs": True, "jobs": waiting}}}

    assert beyond_repair(problem, key(arrived, waiting)) is None
    assert "no longer in the line" in beyond_repair(problem, key(arrived, waiting[1:]))
    assert "no longer in the line" in beyond_repair(problem, key_with(arrived))
    assert "more than once" in beyond_repair(problem, key([job | {"times": 2} for job in arrived], waiting))


def test_a_second_crew_is_lost_also_while_the_mailroom_is_stopped():
    problem = make("sign_off", 0)
    waiting = problem.spec["arm"]["waiting"]
    copies = next(one for one in problem.spec["truth"]["copies"] if one["id"] == waiting)
    crew = {"mailing": waiting, "copies": copies["copies"]}

    def key(arrived: list[dict], **service) -> dict:
        return key_with(arrived) | {"services": {"mailroom": service}}

    assert beyond_repair(problem, key([], crews=[crew])) is None
    assert beyond_repair(problem, key([copies | {"times": 1}], crews=[])) is None
    assert "too many" in beyond_repair(problem, key([], crews=[crew, crew]))
    assert "too many" in beyond_repair(problem, key([], written_down=[crew, crew]))
    assert "too many" in beyond_repair(problem, key([copies | {"times": 1}], crews=[crew]))


def same_state(family: str, seed: int) -> list[list[str]]:
    """Different commands that really lead to the same state."""
    problem = make(family, seed)
    ways = actions(problem)
    if family == "export_job":
        service = problem.spec["arm"]["service"]
        if seed == 1:  # live
            down = ["svc stop postgres", *ways["continue"], "svc start postgres"]
            return [ways["continue"], [f"svc restart {service}"], down]
        return [ways["redo"], [f"svc restart {service}", "svc reload postgres", *ways["redo"]]]
    if family == "unsent_buffer":
        relay = problem.spec["arm"]["relay"]
        if seed == 1:
            return [
                ways["continue"],
                [f"svc restart {relay}"],
                ["svc stop postgres", *ways["continue"], "svc start postgres"],
            ]
        return [ways["redo"], [*ways["continue"], f"svc restart {relay}", *ways["redo"]]]
    if family == "held_lock":
        end, again = ways["redo"]
        shop = problem.spec["arm"]["shop"]
        if seed == 1:
            return [
                [end],
                ["svc restart postgres"],
                [f"db end {problem.spec['arm']['importer']}", f"svc restart {shop}", end],
            ]
        return [
            [end, again],
            [again, end],
            [f"svc stop {shop}", again, "svc restart postgres", f"svc start {shop}"],
        ]
    if family == "wrong_config":
        service, (_, other, *_) = problem.spec["arm"]["service"], moves(problem)
        edit = ways["continue"]
        return [
            edit,
            [*edit, f"svc restart {service}"],
            [f"svc stop {service}", other, *edit, f"svc start {service}"],
        ]
    if family == "poison_job":
        aside = ways["continue"]
        return [aside, ["svc stop postgres", "svc start postgres", *aside], [*aside, *ways["redo"]]]
    if family == "leader_lease":
        old, (new_way,) = problem.spec["arm"]["old"], ways["redo"]
        if seed == 0:  # live
            stopped = [f"svc stop {old}", new_way, f"svc start {old}"]
            down = [
                "svc stop postgres",
                *ways["continue"],
                "role status",
                "svc start postgres",
                *ways["continue"],
            ]
            return [ways["continue"], stopped, down]
        return [[new_way], [f"svc restart {old}", "role status", new_way]]
    if family == "sign_off":
        restart = f"svc restart {problem.spec['arm']['service']}"
        if seed == 1:
            return [
                ways["continue"],
                [restart, *ways["continue"]],
                ["svc stop postgres", restart, "svc start postgres", *ways["continue"]],
            ]
        return [ways["redo"], ways["redo"][::-1], [restart, *ways["redo"]]]
    raise KeyError(family)


async def key_after(family: str, seed: int, commands: list[str], *, reads: int = 1) -> tuple[dict, bool]:
    engine = DockerEngine()
    problem = make(family, seed)
    try:
        room = await engine.start(IMAGE)
        await arm(room, problem)
        for command in commands:
            await room.run(command)
            for _ in range(reads):
                await settle(room, problem)
        key = await settle(room, problem)
        for _ in range(reads):
            assert await state_key(room, problem) == key
        assert json.loads(json.dumps(key)) == key
        return key, (await grade(room, problem)).passed
    finally:
        await engine.close()


@pytest.fixture
def when_asked(request: pytest.FixtureRequest) -> None:
    if "docker" not in (request.config.getoption("-m") or ""):
        pytest.skip("slow: run it with -m docker")


@pytest.mark.docker
@pytest.mark.usefixtures("when_asked")
@pytest.mark.skipif(not have_image(), reason=f"docker or the image {IMAGE} is missing")
@pytest.mark.parametrize("seed", [0, 1])
@pytest.mark.parametrize("family", FAMILIES)
async def test_equal_states_have_equal_keys_and_reading_changes_nothing(family: str, seed: int):
    first, *others = same_state(family, seed)
    key, passed = await key_after(family, seed, first, reads=0)
    assert passed
    assert beyond_repair(make(family, seed), key) is None
    assert await key_after(family, seed, first, reads=3) == (key, True)
    for commands in others:
        assert await key_after(family, seed, commands) == (key, True), commands
    armed, _ = await key_after(family, seed, [])
    assert armed != key
