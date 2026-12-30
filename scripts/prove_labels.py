"""The label test, without any AI: what does each kind of copy say about the two rival actions?

For every problem we save the machine once, right after the fault appeared. From that one instant we open a
whole copy and a files-only copy for "continue the work" and for "do it again". One grader judges them all.
The truth comes from machines that are armed afresh and never copied.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

from turning_point import problems
from turning_point.engine import EngineError, Room
from turning_point.engine.virtax import VirtaxEngine


async def judge(room: Room, problem: problems.Problem, way: str) -> bool:
    for command in problems.actions(problem)[way]:
        await room.run(command)
    return (await problems.grade(room, problem)).passed


async def one(engine: VirtaxEngine, image: str, family: str, seed: int) -> dict:
    problem = problems.make(family, seed)
    row: dict = {"family": family, "seed": seed, "kind": problems.solution_kind(problem)}
    room = await engine.start(image)
    try:
        await problems.arm(room, problem)
        await room.flush()
        await room.hold()
        moment = await room.save(f"{family}-{seed}")
    finally:
        await room.close()
    for way in ("continue", "redo"):
        for keep in ("whole", "files"):
            copy = await engine.open(moment, keep=keep)
            try:
                await problems.wait_ready(copy)
                row[f"{way}/{keep}"] = await judge(copy, problem, way)
            finally:
                await copy.close()
        never_copied = await engine.start(image)
        try:
            await problems.arm(never_copied, problem)
            row[f"{way}/truth"] = await judge(never_copied, problem, way)
        finally:
            await never_copied.close()
    await engine.drop(moment)
    return row


async def main() -> int:
    ask = argparse.ArgumentParser()
    ask.add_argument("--image", default=os.environ.get("ROOM_IMAGE"), required="ROOM_IMAGE" not in os.environ)
    ask.add_argument("--families", nargs="*", default=list(problems.FAMILIES))
    ask.add_argument("--seeds", type=int, default=6)
    ask.add_argument("--out", type=Path, default=Path("runs/labels.jsonl"))
    given = ask.parse_args()

    login = (os.environ["ROOM_USER"], os.environ["ROOM_TOKEN"]) if "ROOM_TOKEN" in os.environ else None
    engine = VirtaxEngine(at_once=4, credentials=login)
    began = time.monotonic()
    try:
        jobs = [(family, seed) for family in given.families for seed in range(given.seeds)]
        done = await asyncio.gather(*(one(engine, given.image, *job) for job in jobs), return_exceptions=True)
    finally:
        await engine.close()

    rows = [row for row in done if isinstance(row, dict)]
    broken = [(job, error) for job, error in zip(jobs, done, strict=True) if isinstance(error, BaseException)]
    for job, error in broken:
        if not isinstance(error, EngineError):
            raise error
        print("no result:", *job, error)
    given.out.parent.mkdir(parents=True, exist_ok=True)
    given.out.write_text("".join(json.dumps(row) + "\n" for row in rows))

    right: Counter[str] = Counter()
    print(f"{'problem':22}{'work is':9}" + "".join(f"{way:26}" for way in ("continue", "redo")))
    print(f"{'':31}" + f"{'truth':8}{'whole':8}{'files':10}" * 2)
    for row in rows:
        marks = {key: "pass" if value else "fail" for key, value in row.items() if "/" in key}
        line = "".join(
            f"{marks[f'{way}/truth']:8}{marks[f'{way}/whole']:8}{marks[f'{way}/files']:10}"
            for way in ("continue", "redo")
        )
        print(f"{row['family'] + '-' + str(row['seed']):22}{row['kind']:9}{line}")
        for keep in ("whole", "files"):
            right[keep] += sum(row[f"{way}/{keep}"] == row[f"{way}/truth"] for way in ("continue", "redo"))
    labels = 2 * len(rows)
    print("\nlabels that match the truth:")
    for keep in ("whole", "files"):
        print(f"  {keep:6}{right[keep]}/{labels}")
    print(f"{time.monotonic() - began:.0f} s, {len(broken)} problems without a result")
    # A problem where both ways fail, or both work, would prove nothing. What files-only copies say is only
    # reported: this test must be able to come out against us.
    ways = [(row["continue/truth"], row["redo/truth"], row["kind"]) for row in rows]
    useless = [way for way in ways if way[0] == way[1] or way[2] == ("dead" if way[0] else "live")]
    if useless:
        print(f"{len(useless)} problems do not have the one right way they should have")
    return 0 if rows and not broken and not useless and right["whole"] == labels else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
