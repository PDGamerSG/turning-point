"""A copy gets a name of its own, and restic decides by that name whether a lock is left over.

    python scripts/restic_names.py

First the machine with the dead backup: its name, and what `unlock` does, on the original, in a whole copy, and
in a copy of the disk. Then the ways that incidents/restic/PREDICTION.md names, on fresh
machines of which no point is ever taken.
"""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path

from prove_never_copied import play

from turning_point.check import incident, read
from turning_point.engine import EngineError
from turning_point.engine.virtax import Shape, VirtaxEngine

FOLDER = Path("incidents/restic")
WAYS = [  # file, commands by a word that only they have, solved as predicted?, how many machines
    ("live", ["remove-all", "backup.sh"], False, 5),
    ("live", ["backup.sh", "&& "], True, 3),
    ("dead", ["remove-all"], True, 3),
    ("dead", [" unlock;"], True, 3),
]


def case(name: str):
    said = read((FOLDER / f"{name}.toml").read_text())
    return incident(said | {"image": os.environ.get("ROOM_IMAGE") or said["image"]})


def full(broken, word: str) -> str:
    if word == "&& ":  # forget and prune alone
        return next(move for move in broken.moves if "forget" in move and "unlock" not in move)
    return next(move for move in broken.moves if word in move)


async def names(engine: VirtaxEngine) -> dict:
    broken, seen = case("dead"), {}
    locks = next(move for move in broken.moves if "list locks" in move)

    async def tell(room) -> dict:
        name = (await room.run("hostname", user="root")).output.strip()
        before = (await room.run(locks, user="root", timeout=60)).output.split()
        said = await room.run(full(broken, " unlock;").split(";")[0], user="root", timeout=60)
        after = (await room.run(locks, user="root", timeout=60)).output.split()
        return {
            "name": name,
            "locks": len(before),
            "unlock said": said.output[-300:],
            "locks after": len(after),
        }

    room = await engine.start(broken.image)
    try:
        await broken.ready(room)
        await broken.arm(room)
        await room.flush()
        moment = await room.save("names")
        for keep in ("whole", "files"):
            copy = await engine.open(moment, keep=keep)
            try:
                await broken.ready(copy)
                seen[f"{keep} copy"] = await tell(copy)
            finally:
                await copy.close()
        seen["the original"] = await tell(room)
    finally:
        await room.close()
    return seen


async def main() -> None:
    login = (os.environ["ROOM_USER"], os.environ["ROOM_TOKEN"]) if "ROOM_TOKEN" in os.environ else None
    engine = VirtaxEngine(Shape(memory=384 << 20), at_once=6, credentials=login)
    out = Path("runs/restic-names")
    out.mkdir(parents=True, exist_ok=True)
    try:
        seen = await names(engine)
        print(json.dumps(seen, indent=1), flush=True)

        async def one(file: str, words: list[str], predicted: bool, number: int) -> dict:
            broken = case(file)
            row = {"machine": file, "way": words, "predicted": predicted, "number": number}
            try:
                row["solved"], row["state"] = await play(
                    engine, broken, [full(broken, word) for word in words]
                )
            except EngineError as error:
                row["solved"], row["state"] = None, str(error)
            print(json.dumps(row), flush=True)
            return row

        rows = await asyncio.gather(*(one(f, w, p, n) for f, w, p, times in WAYS for n in range(times)))
        (out / "restic.json").write_text(json.dumps({"names": seen, "never copied": rows}, indent=1) + "\n")
    finally:
        await engine.close()


if __name__ == "__main__":
    asyncio.run(main())
