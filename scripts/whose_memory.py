"""Which machines of a group must keep their memory, so that a rehearsal tells the truth?

    whose_memory.py incidents/failover/incident.toml "standby: /incident/standby.sh promote" [--out FILE]

Breaks the group, captures all its machines at one instant, and opens that instant once for every set of
machines: those in the set keep their memory, the others start again from their disks. Then it gives the
command, and says what became of the group. Needs Virtax, and ROOM_IMAGE, ROOM_USER and ROOM_TOKEN as
scripts/room-image.sh sets them.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import time
from itertools import combinations
from pathlib import Path

from turning_point.check import incident, read
from turning_point.engine.apart import ApartEngine
from turning_point.engine.group import GroupEngine
from turning_point.engine.virtax import Shape, VirtaxEngine


async def main() -> int:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("file", type=Path)
    ask.add_argument("command")
    ask.add_argument("--rooms", type=int, default=12, help="machines at the same time")
    ask.add_argument("--times", type=int, default=1, help="how often each set is opened")
    ask.add_argument(
        "--loses", help="fail unless it is lost exactly where these keep theirs, as in primary+app"
    )
    ask.add_argument(
        "--own-network",
        action="store_true",
        help="copy the network too, with its addresses; needs the patches in virtax-patch/",
    )
    ask.add_argument("--out", type=Path)
    given = ask.parse_args()
    said = read(given.file.read_text())
    broken, names = incident(said), list(said["machines"])
    login = (os.environ["ROOM_USER"], os.environ["ROOM_TOKEN"])
    one = VirtaxEngine(Shape(memory=512 << 20), at_once=given.rooms, credentials=login)
    make = ApartEngine if given.own_network else GroupEngine
    engine = make(one, said["machines"], at_once=given.rooms)
    began = time.monotonic()

    def say(text: str) -> None:
        print(f"{time.monotonic() - began:6.1f} s  {text}", flush=True)

    async def tried(moment, kept: tuple[str, ...]) -> dict:
        room = await engine.open(moment, keep=kept)
        try:
            await broken.ready(room)
            before = await broken.state(room)
            done = await room.run(given.command, user=broken.user, timeout=broken.move_seconds)
            state = await broken.state(room)
            lost = broken.beyond_repair(state)
            word = "LOST" if lost else "solved" if await broken.passes(room) else "not solved"
            say(f"{'+'.join(kept) or 'none':28} {word:10} {lost or ''}")
            return {"kept": kept, "result": word, "code": done.code, "before": before, "after": state}
        finally:
            await room.close()

    try:
        room = await engine.start(os.environ.get("ROOM_IMAGE") or said["image"])
        try:
            await broken.ready(room)
            say("all machines are up")
            await broken.arm(room)
            say(f"broken: {json.dumps(await broken.state(room))}")
            await room.flush()
            await room.hold()
            moment = await room.save("instant")
            say(f"captured, {moment.seconds['ready']:.2f} s until the last point was ready")
        finally:
            await room.close()
        sets = [some for size in range(len(names), -1, -1) for some in combinations(names, size)]
        found = await asyncio.gather(*(tried(moment, some) for some in sets for _ in range(given.times)))
        if given.out:
            given.out.write_text(json.dumps({"command": given.command, "tries": found}, indent=1) + "\n")
    finally:
        await one.close()
    if given.loses:
        needed = set(given.loses.split("+"))
        odd = [one for one in found if (one["result"] == "LOST") != (needed <= set(one["kept"]))]
        print(f"{len(found) - len(odd)} of {len(found)} as expected")
        return int(bool(odd))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
