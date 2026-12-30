"""Stop point 1: does a whole copy keep live state that a files-only copy of the same instant loses?

One Postgres machine, one uncommitted change held open by a program inside it. No AI involved.
"""

from __future__ import annotations

import asyncio
import json
import sys
import time

from turning_point.engine.virtax import Shape, VirtaxEngine

IMAGE = "docker.io/library/postgres:17-trixie"
PSQL = "psql -U postgres -h 127.0.0.1 -Atc"
LOCKS = f"{PSQL} \"select count(*) from pg_stat_activity where state = 'idle in transaction'\""
PRICE = f'{PSQL} "select price from items where id = 1"'
HOLDER = (
    "mkfifo /tmp/hold; (exec 3<>/tmp/hold; setsid psql -U postgres -h 127.0.0.1 <&3 >/tmp/hold.log 2>&1 &) ; "
    "echo 'begin; update items set price = 1 where id = 1;' > /tmp/hold"
)


async def ready(room, seconds: float = 60) -> float:
    began = time.monotonic()
    while time.monotonic() - began < seconds:
        if (await room.run(f'{PSQL} "select 1"', user="root")).code == 0:
            return time.monotonic() - began
        await asyncio.sleep(0.3)
    raise SystemExit("postgres never answered")


async def look(room) -> dict[str, str]:
    await ready(room)
    return {
        "open_transactions": (await room.run(LOCKS, user="root")).output.strip(),
        "committed_price": (await room.run(PRICE, user="root")).output.strip(),
    }


async def main() -> int:
    engine = VirtaxEngine(Shape(env={"POSTGRES_HOST_AUTH_METHOD": "trust"}))
    seen: dict[str, object] = {}
    try:
        room = await engine.start(IMAGE)
        await ready(room)
        await asyncio.sleep(3)  # the image starts the server twice when it is new
        await ready(room)
        made = "create table items (id int primary key, price int); insert into items values (1, 500);"
        print(await room.run(f'{PSQL} "{made}"', user="root"))
        print(await room.run(HOLDER, user="root"))
        await asyncio.sleep(1)
        seen["original"] = await look(room)
        moment = await room.save("open-transaction")
        seen["seconds"] = moment.seconds
        for keep in ("whole", "files"):
            began = time.monotonic()
            copy = await engine.open(moment, keep=keep)
            first = await look(copy)
            seen[keep] = first | {"seconds_to_first_answer": round(time.monotonic() - began, 2)}
        await room.hold()
        await room.go()
        seen["after_pause"] = await look(room)
    finally:
        await engine.close()
    print(json.dumps(seen, indent=2))
    ok = (
        seen["original"]["open_transactions"] == "1"
        and seen["whole"]["open_transactions"] == "1"
        and seen["files"]["open_transactions"] == "0"
        and seen["whole"]["committed_price"] == seen["files"]["committed_price"] == "500"
    )
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
