"""Does Docker run in a Virtax machine, and does a copy go on? Gives no repair command."""

import asyncio
import sys
import time
import tomllib
from pathlib import Path

from turning_point.engine.virtax import Shape, VirtaxEngine


async def main() -> None:
    import os

    said = tomllib.loads(Path(sys.argv[1]).read_text())
    engine = VirtaxEngine(
        Shape(memory=2560 << 20, cpus=2), credentials=(os.environ["ROOM_USER"], os.environ["ROOM_TOKEN"])
    )
    began = time.monotonic()

    async def run(room, what, command, limit=300):
        since = time.monotonic()
        done = await room.run(command, user="root", timeout=limit)
        print(
            f"--- {what} ({time.monotonic() - since:.1f} s, code {done.code})\n{done.output[-3000:]}",
            flush=True,
        )
        return done

    try:
        room = await engine.start(os.environ["ROOM_IMAGE"])
        print(f"started {time.monotonic() - began:.1f}")
        for _ in range(60):
            if (await room.run("docker info", user="root")).code == 0:
                break
            await asyncio.sleep(1)
        await run(
            room,
            "kernel",
            "uname -a; mount; docker info; tail -20 /var/log/dockerd.log; df -h /; free -m; pwd",
        )
        for command in said["arm"]:
            await run(room, command, command)
        await run(room, "state", said["state"])
        await room.flush()
        await room.hold()
        since = time.monotonic()
        moment = await room.save("armed")
        print(f"saved in {time.monotonic() - since:.1f}")
        await room.close()
        for keep in ("files",):
            since = time.monotonic()
            copy = await engine.open(moment, keep=keep)
            print(f"=== {keep} copy after {time.monotonic() - since:.1f} s")
            for _ in range(60):
                if (await copy.run("docker info", user="root")).code == 0:
                    break
                await asyncio.sleep(1)
            await run(copy, "state", said["state"])
            await run(copy, "state", said["state"])
            if keep == "files":
                look = """uname -r; zcat /proc/config.gz | grep -E 'XATTR|OVERLAY|TMPFS|AIO|URING'; dmesg | tail -15
                mount | grep look; touch /run/look-primary/all/x && echo written
                docker run --name why --network none -v /run/look-primary/all:/var/lib/mysql \
                -v /opt/dbre-academy/labs/mysql/primary.cnf:/etc/mysql/conf.d/dbre.cnf:ro -d dbre-academy/mysql:8.4
                sleep 8; docker logs why 2>&1 | tail -40"""
                await run(copy, "why", look)
            await run(copy, "passes", said["passes"])
            await run(copy, "containers", "docker ps -a; free -m; uptime")
            await copy.close()
    finally:
        await engine.close()


asyncio.run(main())
