"""Why does the running backup give up in some whole copies of incidents/restic/live.toml?

    python scripts/restic_cause.py

One point of the live machine, opened at different ages. No restic command is given in any copy, so neither
the state command nor a repeated command can be the reason. We only look: clock, processes, connections, the
folder of locks, and what restic itself wrote to /srv/backup.log.

What restic 0.15.2 does (cmd/restic/lock.go): a lock is refreshed every 5 minutes (line 71). Once a second
`monitorLockRefresh` compares the wall clock with the last refresh (line 151). At 22.5 minutes (line 75: 30
minus 7.5) it prints "Fatal: failed to refresh lock in time" (line 157), cancels the backup and
removes the lock.
The backup starts a few seconds before the point and needs almost 4 minutes, so it is never refreshed before.

Expected, written down before the first run:

| Copy | If it is the clock | If copying breaks the connection, or the limiter |
|---|---|---|
| opened at once | finishes, the day is saved | gives up |
| opened at once, clock set 25 minutes forward | that line in seconds, lock gone, folder stays | as the first |
| opened 15 minutes after the point | finishes | as the first |
| opened 20 minutes after the point | starts well, that line after about 2 minutes | as the first |
| opened 24 minutes after the point | that line in seconds, lock gone, folder stays | as the first |

If the old copies give up and the young one with the clock set forward does not, it is the age,
but not the clock.
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from pathlib import Path

from turning_point.check import incident, read
from turning_point.engine.virtax import Shape, VirtaxEngine

FORWARD = 25 * 60
COPIES = [("at once", 0, False), ("at once, clock forward", 0, True)]
COPIES += [(f"{age} minutes old", age * 60, False) for age in (15, 20, 24)]
LOOKS = (0, 5, 30, 90, 150, 210, 270)
"""Seconds after the copy was opened."""

LOOK = """
echo "clock $(date +%s) $(date -u)"; echo "uptime $(cut -d' ' -f1 /proc/uptime)"; echo "name $(hostname)"
echo "locks $(ls /srv/repo/backup/locks | wc -l)"; echo "snapshots $(ls /srv/repo/backup/snapshots | wc -l)"
echo "folder of the day: $(ls /srv/export)"
echo "-- processes"; ps -o pid,etime,args | grep 'restic\\|rest-server\\|backup' | grep -v grep
echo "-- connections"; netstat -tn | grep 8000
echo "-- /srv/backup.log"; cat /srv/backup.log
echo "-- /run/rest-server.log"; tail -n 5 /run/rest-server.log
"""


async def main() -> None:
    said = read(Path("incidents/restic/live.toml").read_text())
    broken = incident(said | {"image": os.environ.get("ROOM_IMAGE") or said["image"]})
    login = (os.environ["ROOM_USER"], os.environ["ROOM_TOKEN"]) if "ROOM_TOKEN" in os.environ else None
    engine = VirtaxEngine(Shape(memory=384 << 20), at_once=6, credentials=login, same_name=True)
    rows: list[dict] = []

    async def look(room, copy: str, after: float) -> None:
        asked = time.time()
        seen = (await room.run(LOOK, user="root", timeout=30)).output
        rows.append({"copy": copy, "after": round(after), "outside": round(asked, 1), "seen": seen})
        print(f"\n===== {copy}, {after:.0f} s after it was opened, outside {asked:.0f}\n{seen}", flush=True)

    try:
        room = await engine.start(broken.image)
        try:
            await broken.ready(room)
            await broken.arm(room)
            await look(room, "the original, just before the point", 0)
            await room.flush()
            await room.hold()
            moment = await room.save("restic-cause")
            taken = time.time()
        finally:
            await room.close()

        async def one(copy: str, age: float, forward: bool) -> None:
            await asyncio.sleep(max(0, taken + age - time.time()))
            room = await engine.open(moment)
            opened = time.time()
            print(f"\n##### {copy}: opened {opened - taken:.0f} s after the point", flush=True)
            try:
                if forward:
                    done = await room.run(f"date -s @$(($(date +%s) + {FORWARD}))", user="root")
                    print(f"\n##### {copy}: date -s: {done}", flush=True)
                for after in LOOKS:
                    await asyncio.sleep(max(0, opened + after - time.time()))
                    await look(room, copy, time.time() - opened)
            finally:
                await room.close()

        done = await asyncio.gather(*(one(*copy) for copy in COPIES), return_exceptions=True)
        for copy, failed in zip(COPIES, done, strict=True):
            if failed is not None:
                print(f"\n##### {copy[0]}: NO ANSWER: {failed!r}", flush=True)
    finally:
        out = Path("runs/restic-cause")
        out.mkdir(parents=True, exist_ok=True)
        (out / "looks.json").write_text(json.dumps(rows, indent=1) + "\n")
        await engine.close()


if __name__ == "__main__":
    asyncio.run(main())
