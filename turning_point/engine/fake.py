"""A toy machine for tests: a dictionary in "memory" and a dictionary on "disk", and no real commands.

A files-only copy keeps the disk and runs `boot` again, as a real one would.
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from dataclasses import dataclass, field

from .base import EngineError, Keep, Moment, Result


@dataclass
class State:
    memory: dict = field(default_factory=dict)
    disk: dict = field(default_factory=dict)


Boot = Callable[[State], None]
Shell = Callable[[State, str, str], Result]


class FakeRoom:
    def __init__(self, engine: FakeEngine, state: State, number: int) -> None:
        self.engine, self.state, self.id = engine, state, f"fake-{number}"
        self.held = self.closed = False

    async def run(self, command: str, *, user: str = "ops", timeout: float = 20) -> Result:
        if self.held or self.closed:
            raise EngineError(f"{self.id} is not running")
        return self.engine.shell(self.state, command, user)

    async def flush(self) -> None: ...

    async def save(self, label: str) -> Moment:
        if self.closed:
            raise EngineError(f"{self.id} is closed")
        self.engine.saved += 1
        moment = Moment(f"moment-{self.engine.saved}", label, handle=copy.deepcopy(self.state))
        self.engine.moments[moment.id] = moment
        return moment

    async def hold(self) -> None:
        self.held = True

    async def go(self) -> None:
        self.held = False

    async def close(self) -> None:
        self.closed = True
        self.engine.rooms.pop(self.id, None)


class FakeEngine:
    def __init__(self, boot: Boot, shell: Shell) -> None:
        self.boot, self.shell = boot, shell
        self.rooms: dict[str, FakeRoom] = {}
        self.moments: dict[str, Moment] = {}
        self.made = self.saved = 0

    def _room(self, state: State) -> FakeRoom:
        self.made += 1
        room = FakeRoom(self, state, self.made)
        self.rooms[room.id] = room
        return room

    async def start(self, image: str) -> FakeRoom:
        state = State()
        self.boot(state)
        return self._room(state)

    async def open(self, moment: Moment, *, keep: Keep = "whole") -> FakeRoom:
        if moment.id not in self.moments:
            raise EngineError(f"{moment.id} is gone")
        state = copy.deepcopy(moment.handle)
        if keep == "files":
            state.memory = {}
            self.boot(state)
        return self._room(state)

    async def drop(self, moment: Moment) -> None:
        self.moments.pop(moment.id, None)

    async def close(self) -> None:
        self.rooms.clear()
        self.moments.clear()
