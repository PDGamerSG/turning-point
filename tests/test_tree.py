"""The measuring script, without a machine: what it asks the host module, and how it counts outcomes."""

from __future__ import annotations

import importlib.util
import random
import sys
from pathlib import Path

import pytest
from test_solve import boot, incident, shell

from turning_point.engine import Result
from turning_point.engine.fake import FakeEngine

pytest.importorskip("virtax")

SCRIPT = Path(__file__).parents[1] / "scripts" / "tree.py"


@pytest.fixture(scope="module")
def tree():
    spec = importlib.util.spec_from_file_location("tree_script", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    yield module
    del sys.modules[spec.name]


def reading(tree, **changes):
    given = dict(available=9000.0, held=0.0, put_away=0.0, layers=1, regions=0, vmms=2, links=3, pool=500.0)
    return tree.Reading(**(given | changes))


def test_the_question_to_the_host_module_is_the_one_in_its_abi(tree):
    assert tree.HELD.size == 40 and tree.HELD_CALL == 0xC028780C


def test_the_api_s_own_figures_are_kept(tree):
    error = tree.EngineError("start: no room")
    assert tree.reason(error) == "start: no room"
    error.__cause__ = type("Failed", (Exception,), {"failure": {"given": 3}})()
    assert tree.reason(error) == "start: no room: {'given': 3}"


def test_what_is_left_counts_only_what_is_new(tree):
    clean = reading(tree)
    assert tree.left(clean, reading(tree, available=100.0, layers=0)) == {}
    assert tree.left(clean, reading(tree, layers=3, pool=620.0)) == {"layers": 2, "pool": 120.0}


def test_memory_put_away_still_counts_as_the_copies_memory(tree):
    now = reading(tree, available=8000.0, held=300.0, put_away=100.0, pool=700.0, regions=4)
    assert tree.each(reading(tree), now, 4) == {
        "host_mib_each": 250.0,
        "held_mib_each": 100.0,
        "pool_mib_each": 50.0,
    }


def test_a_machine_that_ended_shares_no_memory_but_still_takes_pool_space(tree):
    now = reading(tree, available=8800.0, held=100.0, pool=700.0, regions=2)
    seen = tree.each(reading(tree), now, 4)
    assert (seen["host_mib_each"], seen["held_mib_each"], seen["pool_mib_each"]) == (100.0, 50.0, 50.0)


async def test_a_command_that_always_does_the_same_makes_no_noise(tree):
    engine = FakeEngine(boot, shell)
    rows = await tree.noise(engine, incident(), 7, random.Random(0))
    assert set(rows) == {tree.NOTHING, tree.CUT, "resume", "resubmit", "kill"}
    assert all(row["states"] == [7] for row in rows.values())
    assert not engine.rooms and not engine.moments


async def test_a_command_with_two_outcomes_is_caught_and_the_difference_is_named(tree):
    turns = iter(range(1000))

    def moody(state, command, user) -> Result:
        return shell(state, "kill" if command == "resume" and next(turns) % 5 == 0 else command, user)

    rows = await tree.noise(FakeEngine(boot, moody), incident(), 10, random.Random(0))
    assert rows["resume"]["states"] == [8, 2]
    assert rows["resume"]["differences"] == [["/paid: 1 | 0"]]
    table = tree.noise_table({"payout": rows})
    assert "2 of 50 copies ended in another state" in table


def test_no_result_is_never_counted_as_another_state(tree):
    row = tree.tally([{"paid": 1}, "start: refused", {"paid": 1}])
    assert row["states"] == [2] and row["no_result"]["count"] == 1
    assert "differences" not in row
