"""Resumes somebody's paused machines if the process that paused them is gone, however it ended.

The check starts this beside itself before it pauses anything, and writes to its input what it holds:
"hold ID" before a pause, "free ID" if the pause was refused, "done" when all run again. An input that ends
without "done" means that the check was killed. Then every machine held is resumed from here.
It cannot help if the whole computer goes down.
"""

from __future__ import annotations

import asyncio
import signal
import sys
from collections.abc import AsyncIterator, Iterable
from contextlib import asynccontextmanager

import virtax

from .base import EngineError


def held(lines: Iterable[str]) -> set[str]:
    """What still has to be resumed after these lines and the end of the input."""
    machines: set[str] = set()
    for line in lines:
        word, _, machine = line.strip().partition(" ")
        if word == "hold":
            machines.add(machine)
        elif word == "free":
            machines.discard(machine)
        elif word == "done":
            machines.clear()
    return machines


class Guard:
    def __init__(self, process: asyncio.subprocess.Process) -> None:
        self.process = process

    async def tell(self, word: str, machine: str = "") -> None:
        try:
            self.process.stdin.write(f"{word} {machine}\n".encode())
            await self.process.stdin.drain()
        except (BrokenPipeError, ConnectionResetError) as error:
            raise EngineError("the process that watches over the paused machines is gone") from error


@asynccontextmanager
async def guard() -> AsyncIterator[Guard]:
    process = await asyncio.create_subprocess_exec(
        *(sys.executable, "-m", "turning_point.engine.guard"),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        start_new_session=True,  # a Ctrl-C or a closed terminal is not meant for it
    )
    try:
        if (await process.stdout.readline()).strip() != b"ready":
            raise EngineError("the process that watches over the paused machines did not start")
        yield Guard(process)
    finally:
        process.stdin.close()
        await process.wait()


async def main() -> int:
    for one in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(one, signal.SIG_IGN)
    print("ready", flush=True)
    machines = held(await asyncio.to_thread(sys.stdin.readlines))
    if not machines:
        return 0
    from .apart import resumed

    async with virtax.AsyncClient() as client:
        still = [one for one in await asyncio.gather(*(resumed(client, one) for one in machines)) if one]
    if still:
        print(f"STILL PAUSED, resume by hand: {', '.join(still)} (vx machine resume ID)", file=sys.stderr)
    return int(bool(still))


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
