"""Is the saved machine the described one, are merges graded, and is nothing left behind when a step fails?"""

from __future__ import annotations

import asyncio
import random

import pytest
from test_solve import boot, incident, never, nothing, shell

from turning_point.engine import EngineError, Result
from turning_point.engine.fake import FakeEngine, FakeRoom
from turning_point.solve import Solver, together


class Busy(FakeRoom):
    """Its own work goes on while files are written out: one step each time, until none is left."""

    async def flush(self) -> None:
        if self.state.memory["left"]:
            self.state.memory["left"] -= 1
            self.state.memory["step"] += 1


class BusyEngine(FakeEngine):
    def _room(self, state):
        self.made += 1
        room = self.rooms[f"fake-{self.made}"] = Busy(self, state, self.made)
        return room


def working(steps: int) -> Solver:
    def begin(state):
        state.memory |= {"step": 0, "left": steps}

    def look(state, command, user):
        return Result(0, str(state.memory["step"]))

    async def step(room):
        return {"step": int((await room.run("look")).output)}

    broken = incident(moves=[], arm=nothing, state=step, passes=never, beyond_repair=lambda state: None)
    return Solver(BusyEngine(begin, look), broken)


async def test_the_saved_machine_is_the_one_that_was_described():
    solver = working(steps=2)
    await solver._start()
    assert solver.table.positions[0].state == {"step": 2}
    assert solver.moments[0].handle.memory["step"] == 2


async def test_a_machine_does_not_move_on_while_it_waits_to_be_saved():
    solver = working(steps=0)
    room = await solver.engine.start("toy")
    async with solver.lock:
        arriving = asyncio.create_task(solver._arrive(room, depth=0, by_cut=False))
        for _ in range(20):
            await asyncio.sleep(0)
        assert room.held
    await arriving
    assert solver.moments[0].handle.memory["step"] == solver.table.positions[0].state["step"]


async def test_a_machine_that_never_stops_changing_is_an_error_and_no_position():
    solver = working(steps=10**6)
    with pytest.raises(EngineError, match="kept changing"):
        await solver.solve()
    assert not solver.table.positions and not solver.engine.rooms


def hidden(state, command, user):
    """`repair` and `thorough` also do something that the state does not show."""
    if command in ("fast", "thorough"):
        state.memory["work"] = "moved"
    if command in ("repair", "thorough"):
        state.disk["well"] = True
    if command == "well":
        return Result(0 if state.disk.get("well") else 1, "")
    return shell(state, command, user)


async def well(room):
    return (await room.run("well")).code == 0


async def test_a_repair_that_the_state_does_not_show_is_noticed():
    broken = incident(moves=["repair"], passes=well)
    table = await Solver(FakeEngine(boot, hidden), broken).solve(audits=1)
    assert not table.positions[0].proven_lost
    assert table.audit["different"] > 0


@pytest.mark.parametrize("moves", [["fast", "thorough"], ["thorough", "fast"]])
async def test_a_merge_of_two_machines_that_are_graded_differently_is_noticed(moves):
    broken = incident(moves=moves, passes=well)
    table = await Solver(FakeEngine(boot, hidden), broken).solve(audits=100)
    assert table.audit["grades_compared"] == table.audit["merges_checked"] > 0
    assert table.audit["different"] > 0


async def test_a_way_in_that_leads_elsewhere_the_second_time_is_noticed():
    """Every command afterwards ends as expected, so only the state on arrival shows it."""
    ends = iter([])

    def moody(state, command, user):
        if command == "kick":
            state.memory["work"] = next(ends, "none")
        return shell(state, command, user)

    solver = Solver(FakeEngine(boot, moody), incident(moves=["kick"], passes=never))
    audit = solver._audit

    async def by_command_only(*given):
        nonlocal ends
        solver.twins, ends = [one for one in solver.twins if one[2]][:1], iter(["moved"])
        await audit(*given)

    solver._audit = by_command_only
    table = await solver.solve(audits=1)
    assert table.audit["merges_checked"] == table.audit["different"] == 1
    assert table.positions[1].open_because and "kick" in table.positions[1].open_because


async def test_when_one_copy_fails_the_others_are_ended_before_their_point_is_dropped():
    """One grader breaks at once, the moves beside it are still running."""
    dropped_while_running, running = [], 0

    class Slow(FakeEngine):
        async def drop(self, moment):
            dropped_while_running.append(running)
            await super().drop(moment)

    async def slow_state(room):
        nonlocal running
        running += 1
        try:
            await asyncio.sleep(0.05)
            return {"work": room.state.memory["work"], "paid": room.state.disk["paid"]}
        finally:
            running -= 1

    async def breaks(room):
        raise RuntimeError("not a machine's fault")

    engine = Slow(boot, shell)
    before = asyncio.all_tasks()
    solver = Solver(engine, incident(state=slow_state))
    await solver._start()
    solver.incident = incident(state=slow_state, passes=breaks)
    solver.twins = [(0, 0, "look")]
    with pytest.raises(RuntimeError):
        await solver._audit(1, random.Random(0))
    assert dropped_while_running == [0]
    assert asyncio.all_tasks() == before and not engine.rooms


async def test_together_ends_its_jobs_when_it_is_cancelled_itself():
    ended = []

    async def job(name):
        try:
            await asyncio.sleep(60)
        finally:
            await asyncio.sleep(0)
            ended.append(name)

    whole = asyncio.create_task(together(job(name) for name in "ab"))
    await asyncio.sleep(0.01)
    whole.cancel()
    with pytest.raises(asyncio.CancelledError):
        await whole
    assert ended == ["a", "b"]
    assert await together([asyncio.sleep(0, "x"), asyncio.sleep(0, "y")]) == ["x", "y"]


async def test_a_machine_that_dies_once_does_not_spoil_the_check_of_the_lost_positions():
    engine, died = FakeEngine(boot, shell), []
    opened = engine.open

    async def fragile(moment, *, keep="whole"):
        if solver.table.audit and not died:  # the audit of the merges is done, that of the losses begins
            died.append(moment.id)
            raise EngineError("resume: the machine cannot do this in the phase it is in")
        return await opened(moment, keep=keep)

    engine.open = fragile
    solver = Solver(engine, incident())
    table = await solver.solve(audits=1)
    assert died and table.audit["failed"] == 0
    assert table.audit["moves_from_lost"] == table.audit["lost_checked"] * len(table.moves) > 0
