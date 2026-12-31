"""Do two PostgreSQL servers stay connected in a late copy? With Virtax's clock, and with that of the point.

A primary and a standby that follows it, with PostgreSQL's own time limits: a replication connection that was
silent for 60 seconds is ended. They are captured together, once. That instant is opened at once, and again
when it is older than the limit, each time as Virtax does it and with the clock of the point. Nothing was
silent in the original, so an ended connection in a copy is not true of it.

Needs the patched Virtax (virtax-patch/install.sh) and the image of incidents/failover.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import time
from pathlib import Path

from turning_point.check import incident, read
from turning_point.engine.group import GroupEngine
from turning_point.engine.virtax import Shape, VirtaxEngine

FILE = Path(__file__).parent.parent / "incidents/failover/incident.toml"
AHEAD = "echo $(($(date +%s) - $(cut -d. -f1 /proc/uptime)))"
"""Clock minus uptime. It only changes when somebody sets the clock."""


async def main() -> int:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("--ages", type=int, nargs="+", default=[0, 90, 180])
    given = ask.parse_args()
    said = read(FILE.read_text())
    broken = incident(said)
    machines = {name: env | {"WAL_TIMEOUT": "60s"} for name, env in said["machines"].items()}
    login = (os.environ["ROOM_USER"], os.environ["ROOM_TOKEN"])
    one = VirtaxEngine(Shape(memory=512 << 20), at_once=6, credentials=login)
    engine = GroupEngine(one, machines, at_once=6)
    wrong = 0

    async def look(room) -> tuple[bool, int]:
        state = await broken.state(room)
        base = int((await room.run(f"primary: {AHEAD}", user="root")).output)
        return bool(state["primary"]["followed_by"] and state["standby"]["follows"]), base

    try:
        room = await engine.start(os.environ["ROOM_IMAGE"])
        try:
            await broken.ready(room)
            await broken.arm(room)
            follows, base = await look(room)
            assert follows, "the standby does not follow in the original"
            await room.flush()
            await room.hold()
            moment, began = await room.save("clock"), time.monotonic()
        finally:
            await room.close()
        print("age of the point | clock of the copy | jumped by | replication", flush=True)
        for age in given.ages:
            await asyncio.sleep(max(0, age - (time.monotonic() - began)))
            for keep in (False, True):
                old = time.monotonic() - began
                copy = await engine.open(moment, keep_clock=keep)
                try:
                    await asyncio.sleep(5)
                    follows, now = await look(copy)
                finally:
                    await copy.close()
                which = "of the point" if keep else "as Virtax sets it"
                print(
                    f"{old:4.0f} s | {which:17} | {now - base:4} s | {'goes on' if follows else 'ENDED'}",
                    flush=True,
                )
                expected = keep or old < 50
                wrong += follows != expected or (keep and abs(now - base) > 3)
    finally:
        await one.close()
    print("as expected" if not wrong else f"{wrong} rows are not as expected")
    return int(bool(wrong))


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
