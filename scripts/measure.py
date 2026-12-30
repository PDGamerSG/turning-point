"""How many copies can one GitHub runner make and throw away? Sets the budget for collecting data."""

from __future__ import annotations

import asyncio
import json
import statistics
import time
from pathlib import Path

from prove_whole_copy import IMAGE, ready

from turning_point.engine.virtax import Shape, VirtaxEngine

ROUNDS = 3


async def one(engine, moment, keep) -> dict[str, float]:
    marks = [time.monotonic()]
    room = await engine.open(moment, keep=keep)
    marks.append(time.monotonic())
    await ready(room)
    marks.append(time.monotonic())
    await room.close()
    marks.append(time.monotonic())
    names = ("open", "answer", "close")
    return {name: b - a for name, a, b in zip(names, marks, marks[1:], strict=False)}


def free_mib() -> int:
    lines = dict(line.split(":") for line in Path("/proc/meminfo").read_text().splitlines())
    return int(lines["MemAvailable"].split()[0]) // 1024


async def main() -> None:
    engine = VirtaxEngine(
        at_once=17, shape=Shape(memory=512 << 20, cpus=1, env={"POSTGRES_HOST_AUTH_METHOD": "trust"})
    )
    report: dict[str, object] = {"free_mib_before": free_mib()}
    try:
        room = await engine.start(IMAGE)
        await ready(room)
        await asyncio.sleep(3)
        await room.flush()
        saves = [await room.save(f"m{i}") for i in range(6)]
        report["save"] = [{k: round(v, 3) for k, v in one.seconds.items()} for one in saves]
        await room.hold()
        for keep in ("whole", "files"):
            for at_once in (1, 4, 8, 16):
                began = time.monotonic()
                done = []
                for _ in range(ROUNDS):
                    done += await asyncio.gather(*(one(engine, saves[-1], keep) for _ in range(at_once)))
                spent = time.monotonic() - began
                row = {k: round(statistics.median(d[k] for d in done), 3) for k in done[0]}
                row |= {"copies_per_minute": round(len(done) / spent * 60), "free_mib": free_mib()}
                report[f"{keep}_{at_once}"] = row
    finally:
        await engine.close()
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
