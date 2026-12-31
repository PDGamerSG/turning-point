"""Compare both clocks on one worker. Run from the project root after install.sh."""

import asyncio
import json
import os
import subprocess
import tempfile
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path

from turning_point.check import incident, read
from turning_point.engine import EngineError
from turning_point.engine.virtax import Shape, VirtaxEngine, limited

TOLERANCE = 3
OLD = 24 * 60


async def run(room, command, timeout=20):
    result = await room.run(command, user="root", timeout=timeout)
    if result.code:
        raise EngineError(f"{room.id} exit {result.code} running {command!r}\n{result.output}")
    return result.output.strip()


async def watch(room):
    with tempfile.TemporaryDirectory() as directory:
        binary = Path(directory) / "clock"
        subprocess.run(["cc", "-static", "-Os", "-s", "virtax-patch/clock.c", "-o", binary], check=True)
        await limited(
            "send clock",
            room.engine.client.fs.write(
                room.id, "/usr/local/bin/watch-clock", binary.read_bytes(), mode=0o755, user="root"
            ),
        )
    await run(
        room,
        """set -e
mkfifo /run/clock.pipe
setsid /usr/local/bin/watch-clock </dev/null >/run/clock.log 2>&1 &
read -r sample </run/clock.pipe
echo "$sample"
""",
    )


@dataclass
class Sample:
    host: float
    wall: float
    mono: float
    jump: float
    largest: float
    uptime: float
    locks: int
    snapshots: int
    running: int


async def sample(room):
    start = time.time()
    text = await run(
        room,
        """set -e
read -r sample </run/clock.pipe
echo "$sample"
cut -d' ' -f1 /proc/uptime
for d in locks snapshots; do
    test -d /srv/repo/backup/$d
    find /srv/repo/backup/$d -type f | wc -l
done
if pgrep -x restic >/dev/null; then echo 1; else echo 0; fi
test "$(hostname)" = backup
""",
    )
    values = text.split()
    return Sample((start + time.time()) / 2, *map(float, values[:5]), *map(int, values[5:]))


def errors(row, base, keep, max_run, old):
    ran = row.mono - base.mono
    away = row.host - base.host - ran
    expected = 0 if keep else away
    checks = {
        "wall": (row.wall, base.wall + ran if keep else row.host),
        "jump": (row.jump, expected),
        "largest step": (row.largest, expected),
        "uptime change": (row.uptime - base.uptime, ran),
    }
    wrong = [
        f"{name} expected {want:.2f}" for name, (got, want) in checks.items() if abs(got - want) > TOLERANCE
    ]
    if not -0.1 <= ran <= max_run + TOLERANCE:
        wrong.append(f"monotonic advanced {ran:.2f}s, budget {max_run:.2f}s")
    if not old and (row.locks, row.snapshots, row.running) != (1, 3, 1):
        wrong.append("expected one lock, three snapshots and a running backup")
    return wrong


async def outcome(room, keep):
    # The job holds this lock until it has also removed any day it saved.
    await run(room, "flock /run/backup.lock true", timeout=360)
    log = await run(room, "cat /srv/backup.log")
    state = json.loads(await run(room, "/incident/state.sh", timeout=90))
    print(f"keep={keep} {room.id} {state}\n{log}", flush=True)
    expected = {
        "days": "14 15 16 17" if keep else "14 15 16",
        "fourth_day": "in a good snapshot" if keep else "not in the repository",
        "its_folder": "gone" if keep else "there",
        "locks": 0,
        "backup": "not running",
        "check": "good",
    }
    wrong = [f"keep={keep} expected {key}={value}" for key, value in expected.items() if state[key] != value]
    failed = "failed to refresh lock in time" in log
    if failed == keep or (" saved" in log) != keep:
        wrong.append(f"keep={keep} unexpected backup log")
    return wrong


@asynccontextmanager
async def copy(engine, point, keep):
    room = await engine.open(point, keep_clock=keep)
    try:
        yield room
    finally:
        await room.close()


async def prove(engine):
    case = incident(
        read(Path("incidents/restic/live.toml").read_text()) | {"image": os.environ["ROOM_IMAGE"]}
    )
    original = await engine.start(case.image)
    try:
        await case.ready(original)
        await watch(original)
        await case.arm(original)
        await original.flush()
        base = await sample(original)
        await original.hold()
        held = time.monotonic()
        point = await original.save("clock")
        print(f"One point {point.id} from {original.id}, timings {point.seconds}", flush=True)
    finally:
        await original.close()

    failures = []
    print(
        "reading             age         host         wall      mono"
        "    uptime      jump   largest locks snaps live"
    )

    def report(name, row, keep=False, budget=0, old=False):
        wrong = errors(row, base, keep, budget, old)
        failures.extend(f"{name} {why}" for why in wrong)
        print(
            f"{name:17} {row.host - base.host:6.1f} {row.host:12.1f} {row.wall:12.1f} "
            f"{row.mono:9.2f} {row.uptime:9.2f} {row.jump:9.2f} {row.largest:9.2f} "
            f"{row.locks:5} {row.snapshots:5} {row.running:4}  {' '.join(wrong) or 'ok'}",
            flush=True,
        )

    report("original", base)
    for age in (0, 60, OLD):
        await asyncio.sleep(max(0, held + age - time.monotonic()))
        started = time.monotonic()
        async with copy(engine, point, False) as stock, copy(engine, point, True) as kept:
            ordinary = await sample(stock)
            report(f"{age}s default", ordinary, False, time.monotonic() - started, age == OLD)
            before = await sample(kept)
            report(f"{age}s keep", before, True, time.monotonic() - started, age == OLD)
            if age == 60:
                await asyncio.sleep(6)
                await kept.hold()
                await asyncio.sleep(10)
                await kept.go()
                resumed = await sample(kept)
                report("after resume", resumed, True, time.monotonic() - started - 10)
                if not 5 <= resumed.mono - before.mono <= resumed.host - before.host - 10 + TOLERANCE:
                    failures.append("parent lost running time or counted the pause")
                await kept.flush()
                await kept.hold()
                await asyncio.sleep(10)
                child_point = await kept.save("child")
                async with copy(engine, child_point, True) as child:
                    nested = await sample(child)
                    report("child", nested, True, time.monotonic() - started - 20)
                    if not 0 <= nested.mono - resumed.mono <= nested.host - resumed.host - 10 + TOLERANCE:
                        failures.append("child lost running time or counted the hold before capture")
            if age == OLD:
                for wrong in await asyncio.gather(outcome(stock, False), outcome(kept, True)):
                    failures.extend(wrong)
        if age != OLD:
            print(f"Next pair at {60 if age == 0 else OLD}s from the same hold", flush=True)
    if failures:
        raise SystemExit("\n".join(failures))
    print("All clock readings and both backup outcomes matched the prediction.")


async def main():
    engine = VirtaxEngine(
        Shape(memory=384 << 20),
        credentials=(os.environ["ROOM_USER"], os.environ["ROOM_TOKEN"]),
        same_name=True,
    )
    try:
        await engine.reach()
        async with asyncio.timeout(34 * 60):
            await prove(engine)
    finally:
        await engine.close()


if __name__ == "__main__":
    asyncio.run(main())
