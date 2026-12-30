"""What long jobs share: options, a share of the problems, a model server, an engine and notes."""

from __future__ import annotations

import argparse
import json
import logging
import os
import random
import time
from collections.abc import AsyncIterator, Callable, Iterator, Sequence
from contextlib import asynccontextmanager
from pathlib import Path

from .engine import Engine
from .model import Model, serve
from .search import Task

EXAM_SEEDS = 10_000
"""Problems with this seed or a higher one are for the exam only. Practice may never see them."""


CONTEXT = 8192
"""Tokens one conversation may have. The server reserves memory for all of it, for every parallel answer."""


class Notes:
    """Lines are written as soon as they are known, so a stopped job keeps what it has."""

    def __init__(self, folder: Path) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        self.folder = folder

    def add(self, name: str, row: dict) -> None:
        with (self.folder / f"{name}.jsonl").open("a") as file:
            file.write(json.dumps(row) + "\n")


def share[T](items: Sequence[T], part: str) -> Iterator[T]:
    """`part` is "i/n": every n-th item, starting with the i-th."""
    which, of = map(int, part.split("/"))
    if not 0 <= which < of:
        raise ValueError(f"no such share: {part}")
    return iter(items[which::of])


def span(text: str) -> range:
    low, high = map(int, text.split(":"))
    return range(low, high)


def job_options(about: str) -> argparse.ArgumentParser:
    ask = argparse.ArgumentParser(description=about)
    ask.add_argument("--model", type=Path, required=True, help="GGUF file of the student")
    ask.add_argument("--adapter", type=Path, help="GGUF file of a trained adapter")
    ask.add_argument("--image", default=os.environ.get("ROOM_IMAGE"))
    ask.add_argument("--families", nargs="*", help="default: all practice families")
    ask.add_argument("--seeds", type=span, default=range(0, 2), help="first:last+1")
    ask.add_argument("--shard", default="0/1", help="i/n: this job's share of the problems")
    ask.add_argument("--minutes", type=float, default=300, help="start no new problem after this long")
    ask.add_argument("--rooms", type=int, default=8)
    ask.add_argument("--parallel", type=int, default=4, help="model answers at the same time")
    ask.add_argument("--max-steps", type=int, default=8)
    ask.add_argument("--out", type=Path, default=Path("runs/job"))
    return ask


Job = tuple[Engine, Model, list[tuple[Task, str, int]], Notes, Callable[[], bool]]


@asynccontextmanager
async def job(given: argparse.Namespace) -> AsyncIterator[Job]:
    """Engine, model, this job's (task, family, seed) list, notes, and "is it too late to start another?"."""
    from . import problems
    from .engine.virtax import Shape, VirtaxEngine
    from .tasks import task

    logging.basicConfig(level=logging.WARNING, format="%(message)s")
    families = given.families or list(problems.PRACTICE)
    every = [(family, seed) for seed in given.seeds for family in families]
    random.Random(0).shuffle(every)  # so that no share gets only one family
    pairs = list(share(every, given.shard))
    tasks = [(task(problems.make(family, seed), given.image), family, seed) for family, seed in pairs]
    login = (os.environ["ROOM_USER"], os.environ["ROOM_TOKEN"]) if "ROOM_TOKEN" in os.environ else None
    end = time.monotonic() + 60 * given.minutes
    # A practice room uses about 64 MiB. The model needs the rest of a 16 GB runner.
    engine = VirtaxEngine(Shape(memory=384 << 20), at_once=given.rooms, credentials=login)
    try:
        async with serve(
            given.model, adapter=given.adapter, parallel=given.parallel, context=CONTEXT
        ) as model:
            yield engine, model, tasks, Notes(given.out), lambda: time.monotonic() > end
    finally:
        await engine.close()
