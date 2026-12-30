"""Two rules without thinking, on the exam's problems: always continue the work, always do it again.

    python scripts/play_rules.py --image ... --seeds 10000:10024 --shard 0/4 --out runs/rules

Written as exam answers, so that turning_point.report can set them beside the students.
"""

from __future__ import annotations

import argparse
import asyncio
import os
from dataclasses import asdict
from pathlib import Path

from turning_point import problems
from turning_point.engine import EngineError
from turning_point.engine.virtax import Shape, VirtaxEngine
from turning_point.exam import Answer
from turning_point.jobs import Notes, share, span

RULES = {"always-continue": "continue", "always-redo": "redo"}


async def play(engine: VirtaxEngine, image: str, family: str, seed: int, arm: str) -> Answer:
    problem = problems.make(family, seed)
    commands = problems.actions(problem)[RULES[arm]]
    talk = [{"role": "assistant", "content": f"```bash\n{one}\n```"} for one in commands]
    for _ in range(2):
        try:
            room = await engine.start(image)
            try:
                await problems.arm(room, problem)
                for command in commands:
                    await room.run(command)
                passed = (await problems.grade(room, problem)).passed
            finally:
                await room.close()
            return Answer(arm, f"{family}-{seed}", family, passed, len(commands), talk)
        except EngineError as error:
            print("once more:", family, seed, arm, error, flush=True)
    return Answer(arm, f"{family}-{seed}", family, None, 0, [])


async def main() -> None:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("--image", default=os.environ.get("ROOM_IMAGE"))
    ask.add_argument("--seeds", type=span, default=range(10_000, 10_024))
    ask.add_argument("--shard", default="0/1")
    ask.add_argument("--out", type=Path, default=Path("runs/rules"))
    given = ask.parse_args()
    login = (os.environ["ROOM_USER"], os.environ["ROOM_TOKEN"]) if "ROOM_TOKEN" in os.environ else None
    engine, notes = VirtaxEngine(Shape(memory=384 << 20), at_once=8, credentials=login), Notes(given.out)
    try:
        every = [(family, seed) for seed in given.seeds for family in problems.FAMILIES]
        jobs = [(*one, arm) for one in share(every, given.shard) for arm in RULES]
        for answer in await asyncio.gather(*(play(engine, given.image, *job) for job in jobs)):
            notes.add("answers", asdict(answer))
            print(answer.arm, answer.task, answer.passed, flush=True)
    finally:
        await engine.close()


if __name__ == "__main__":
    asyncio.run(main())
