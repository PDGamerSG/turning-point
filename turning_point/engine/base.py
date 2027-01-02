"""What the rest of the project needs from a machine. Nothing outside this package knows about Virtax."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

Keep = Literal["whole", "files"]
"""What a copy keeps: everything (memory, processes, disk), or only the disk, booted again."""

TIMED_OUT = 124
ENDED_BY_SIGNAL = (137, 143)
OUTPUT_LIMIT = 4000


NO_ANSWER = {
    TIMED_OUT: "it ran out of time",
    126: "it, or something in it, cannot be executed",
    127: "it, or something in it, was not found",
    137: "it was killed",
}
"""Exit codes of `passes` that say nothing about the machine. 0 is solved, any other code is not solved."""


class EngineError(RuntimeError):
    """The machinery failed. This says nothing about the agent and never counts as an agent failure."""


class Places(asyncio.Semaphore):
    """Allow half an hour per waiter, including this one."""

    wait_seconds = 30 * 60
    waiting = 0

    async def acquire(self) -> bool:
        self.waiting += 1
        seconds = self.wait_seconds * self.waiting
        try:
            async with asyncio.timeout(seconds):
                return await super().acquire()
        except TimeoutError as error:
            raise EngineError(f"no free place in {seconds} s") from error
        finally:
            self.waiting -= 1


@dataclass(frozen=True)
class Result:
    """One finished command. `code` is 124 when our time limit ended it."""

    code: int
    output: str


@dataclass(frozen=True)
class Moment:
    """A saved instant of a room. Copies are made from it; the room itself is never rolled back."""

    id: str
    label: str
    seconds: dict[str, float] = field(default_factory=dict)
    handle: Any = field(default=None, repr=False, compare=False)


class Room(Protocol):
    """One running machine."""

    id: str

    async def run(self, command: str, *, user: str = "ops", timeout: float = 20) -> Result: ...

    async def flush(self) -> None:
        """Write files out to the disk. Without it, a files-only copy would lose more than it should."""

    async def save(self, label: str) -> Moment:
        """Works on a running room and on a held one."""

    async def hold(self) -> None:
        """Stand still, so the world does not move on while a model thinks."""

    async def go(self) -> None: ...

    async def close(self) -> None: ...


class Engine(Protocol):
    async def start(self, image: str) -> Room: ...

    async def open(self, moment: Moment, *, keep: Keep = "whole") -> Room: ...

    async def drop(self, moment: Moment) -> None: ...

    async def close(self) -> None:
        """Remove everything this engine made."""


def shorten(text: str, limit: int = OUTPUT_LIMIT) -> str:
    """Keep the start and the end of long output, and say how much is missing."""
    if len(text) <= limit:
        return text
    head, tail = limit * 2 // 3, limit // 3
    return f"{text[:head]}\n... [{len(text) - head - tail} characters left out] ...\n{text[-tail:]}"


async def to_the_end[T](
    work: Coroutine[Any, Any, T], *, on_cancel: Callable[[T], Coroutine[Any, Any, None]] | None = None
) -> T:
    """Finish even under repeated cancellation. Clean up a result the caller will never receive."""
    task, cancelled = asyncio.ensure_future(work), None
    while not task.done():
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError as error:
            if task.cancelled():
                raise
            cancelled = error
        except Exception:
            break
    if cancelled and not task.exception():
        if on_cancel is not None:
            await to_the_end(on_cancel(task.result()))
        raise cancelled
    return task.result()


def ended(code: int, seconds: float, limit: float) -> int:
    """The exit code under `timeout`, whichever one the image has.

    GNU's answers 124. BusyBox's, as in Alpine, ends the command itself, so the code is that of the signal.
    """
    return TIMED_OUT if code in ENDED_BY_SIGNAL and seconds >= limit else code
