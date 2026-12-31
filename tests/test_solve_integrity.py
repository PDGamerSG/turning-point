"""Is the saved machine the described one, are merges graded, and is nothing left behind when a step fails?"""

from __future__ import annotations

import asyncio

import pytest
from test_solve import incident, never, nothing

from turning_point.engine import EngineError, Result
from turning_point.engine.fake import FakeEngine, FakeRoom
from turning_point.solve import Solver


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
