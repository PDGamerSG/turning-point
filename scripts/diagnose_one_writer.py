"""One known shop on the original 48 GiB pool. This is never a blind result."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import io
import json
import os
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from prove_learn_group import KINDS, ids, runbook
from prove_one_writer import prepare, source_book

from turning_point import check, learn
from turning_point.engine import Moment, Room
from turning_point.engine.apart import ApartEngine
from turning_point.engine.base import to_the_end
from turning_point.engine.group import GroupRoom
from turning_point.engine.virtax import Shape, VirtaxEngine

BEGAN = time.monotonic()
FLYING: dict[object, tuple[str, float]] = {}
NAMES = dict(
    zip(source_book()["moves"], ("promote", "stop", "restart-db", "restart-shop", "wait"), strict=True)
)


def say(line: str) -> None:
    print(f"{time.monotonic() - BEGAN:8.1f} {line}", flush=True)


def short(word: learn.Word) -> str:
    return " ".join("cut" if step is None else NAMES[step] for step in word) or "start"


@contextlib.contextmanager
def timing(label: str) -> Iterator[float]:
    key, start = object(), time.monotonic()
    FLYING[key] = label, start
    try:
        yield start
    finally:
        del FLYING[key]


class TracedCopies(learn._Copies):
    """Measure the normal operations, including their queues and retries."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.times: dict[str, float] = {}
        self.number = 0
        self.last_grade = time.monotonic()

    async def capture(
        self, word: learn.Word, parent: Moment | None, expected: str | None = None
    ) -> tuple[str, Moment]:
        with timing("capture " + short(word)) as then:
            state, point = await super().capture(word, parent, expected)
            self.times[point.id] = time.monotonic() - then
            return state, point

    async def grade(self, word: learn.Word, state: str, point: Moment) -> learn.Observation:
        with timing("grade " + short(word)) as then:
            result = await super().grade(word, state, point)
            self.number += 1
            self.last_grade = time.monotonic()
            say(
                f"#{self.number} [{short(word)}] pass={result[1]} capture={self.times[point.id]:.2f}s "
                f"grade={self.last_grade - then:.2f}s retries={self.counts['failed']} "
                f"machines={self.counts['machines']} counterexamples={self.counts['counterexamples']}"
            )
            return result

    async def _close(self, room: Room) -> None:
        with timing("close " + room.id):
            await super()._close(room)

    async def _remove(self, point: Moment) -> None:
        with timing("drop " + point.id):
            await super()._remove(point)
        self.times.pop(point.id, None)

    async def _open(self, point: Moment | None, cut: bool) -> Room:
        with timing("open disks" if cut else "open group"):
            return await super()._open(point, cut)

    async def _look(self, room: Room) -> str:
        with timing("settle " + room.id):
            return await super()._look(room)


async def report() -> None:
    while True:
        await asyncio.sleep(60)
        now = time.monotonic()
        say("in flight: " + ", ".join(f"{label} {now - start:.1f}s" for label, start in FLYING.values()))
        if any(now - start > 90 for _, start in FLYING.values()):
            for task in asyncio.all_tasks():
                if hasattr(asyncio, "print_call_graph"):
                    trace = io.StringIO()
                    asyncio.print_call_graph(task, file=trace)
                    print(trace.getvalue(), flush=True)
                else:
                    task.print_stack(file=sys.stdout)


async def main(kind: str) -> int:
    say(f"Open diagnosis of {kind}. Not a blind trial.")
    source = source_book()
    login = (os.environ["ROOM_USER"], os.environ["ROOM_TOKEN"])
    one = VirtaxEngine(Shape(memory=384 << 20), at_once=9, credentials=login, keep_clock=True)
    engine = ApartEngine(one, source["machines"], at_once=9)
    watcher = asyncio.create_task(report())
    try:
        await engine.rules_known()
        with timing("setup"):
            group = ids(await prepare(engine, source, kind, {}))
        folder = Path("runs/diagnosis")
        folder.mkdir(parents=True, exist_ok=True)
        book, out = folder / "book.toml", folder / "open.json"
        book.write_text(runbook(source))
        args = [str(book), "--own-network", "--see", "nothing", "--rooms", "6", "--out", str(out)]
        for role, machine in group.items():
            args += ["--machine", f"{role}={machine}"]
        # Scope instrumentation to this process. The learner itself logs every retry and reason.
        hold = GroupRoom.hold

        async def timed_hold(room: GroupRoom) -> None:
            with timing("hold " + room.id):
                await hold(room)

        GroupRoom.hold = timed_hold
        learn._Copies = TracedCopies
        status = await learn.main(args)
        if out.exists():
            say(json.dumps(json.loads(out.read_text())["certificate"]))
        return 0 if status in (0, 1) else status
    finally:
        watcher.cancel()
        await to_the_end(engine.close())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=KINDS)
    check.started(lambda: main(parser.parse_args().kind))
