"""Does a whole copy keep live state that a files-only copy of the same instant loses? No AI involved.

A program inside the machine holds an uncommitted price change open. From one saved instant we then
  - open a files-only copy, where the change must be gone;
  - open two whole copies, and commit the change in one and roll it back in the other;
  - copy the copy that committed, to branch again from a branch;
  - look at the original, which must not have noticed any of it.
"""

from __future__ import annotations

import asyncio
import json
import sys
import time

from turning_point.engine import EngineError, Room
from turning_point.engine.virtax import Shape, VirtaxEngine

IMAGE = "docker.io/library/postgres:17-trixie"
SHAPE = Shape(env={"POSTGRES_HOST_AUTH_METHOD": "trust"})
# The first connection of the image's own set-up is over the unix socket only, so TCP means it is done.
PSQL = "psql -U postgres -h 127.0.0.1 -v ON_ERROR_STOP=1 -Atc"
HOLD = (
    "mkfifo /tmp/hold && "
    "(exec 3<>/tmp/hold; setsid psql -U postgres -h 127.0.0.1 <&3 >/tmp/hold.log 2>&1 &) && "
    "echo 'begin; update items set price = 1 where id = 1;' > /tmp/hold"
)


async def sh(room: Room, command: str) -> str:
    done = await room.run(command, user="root")
    if done.code != 0:
        raise EngineError(f"{command}: {done}")
    return done.output.strip()


async def ready(room: Room, seconds: float = 60) -> None:
    began = time.monotonic()
    while (await room.run(f'{PSQL} "select 1"', user="root")).code != 0:
        if time.monotonic() - began > seconds:
            raise EngineError("postgres never answered")
        await asyncio.sleep(0.1)


async def look(room: Room) -> dict[str, int]:
    """The price others see, and how many open transactions hold a changed row."""
    held = (
        "select count(*) from pg_stat_activity "
        "where state = 'idle in transaction' and backend_xid is not null"
    )
    return {
        "price": int(await sh(room, f'{PSQL} "select price from items where id = 1"')),
        "open_changes": int(await sh(room, f'{PSQL} "{held}"')),
    }


async def until(room: Room, wanted: dict[str, int], seconds: float = 10) -> dict[str, int]:
    began = time.monotonic()
    while (seen := await look(room)) != wanted and time.monotonic() - began < seconds:
        await asyncio.sleep(0.1)
    return seen


async def main() -> int:
    held, committed, undone = (
        {"price": 500, "open_changes": 1},
        {"price": 1, "open_changes": 0},
        {"price": 500, "open_changes": 0},
    )
    seen: dict[str, tuple[dict, dict]] = {}
    seconds: dict[str, float] = {}
    engine = VirtaxEngine(SHAPE, at_once=6)
    try:
        room = await engine.start(IMAGE)
        await ready(room)
        await sh(room, f'{PSQL} "create table items (id int primary key, price int)"')
        await sh(room, f'{PSQL} "insert into items values (1, 500)"')
        await sh(room, HOLD)
        seen["original"] = (await until(room, held), held)

        await room.flush()
        await room.hold()
        moment = await room.save("open-change")
        seconds |= moment.seconds
        await room.go()

        copies = {}
        for name, keep in (("files", "files"), ("commit", "whole"), ("rollback", "whole")):
            began = time.monotonic()
            copies[name] = await engine.open(moment, keep=keep)
            await ready(copies[name])
            seconds[f"{name}_first_answer"] = time.monotonic() - began
        seen["files-only copy"] = (await look(copies["files"]), undone)
        seen["whole copy 1"] = (await look(copies["commit"]), held)
        seen["whole copy 2"] = (await look(copies["rollback"]), held)

        await sh(copies["commit"], "echo 'commit;' > /tmp/hold")
        await sh(copies["rollback"], "echo 'rollback;' > /tmp/hold")
        seen["copy 1 after commit"] = (await until(copies["commit"], committed), committed)
        seen["copy 2 after rollback"] = (await until(copies["rollback"], undone), undone)

        await copies["commit"].flush()
        again = await engine.open(await copies["commit"].save("committed"))
        seen["copy of copy 1"] = (await look(again), committed)
        seen["original, afterwards"] = (await look(room), held)
    finally:
        await engine.close()
    wrong = [name for name, (got, wanted) in seen.items() if got != wanted]
    print(json.dumps({"seconds": {k: round(v, 3) for k, v in seconds.items()}}, indent=2))
    for name, (got, wanted) in seen.items():
        print(
            f"{'WRONG' if name in wrong else 'ok':6}{name:24}{got}" + (f" wanted {wanted}" * (name in wrong))
        )
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
