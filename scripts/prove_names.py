"""Is every name answered in a copied network from the first moment on? On real Virtax, no AI.

One of two machines asks for the other's name again and again. The group is captured meanwhile, and
each capture is opened several times at once. A question that is on its way at the instant is lost, and Linux
asks again only after five seconds. The engine must wait for that before it hands a copy over. Checked in
every copy:

  known      nobody is ever told that the name does not exist
  goes on    after the copy was handed over, no answer takes longer than a second

Needs a Virtax with the patches in virtax-patch/, and the image of incidents/failover (only its Python).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shlex
import time

from turning_point.engine.apart import ApartEngine
from turning_point.engine.group import GroupRoom
from turning_point.engine.virtax import Shape, VirtaxEngine

ASK = r"""
import json, os, socket, time
told, done, slow = [], 0, []
while True:
    began = time.monotonic()
    try:
        socket.getaddrinfo("b", 7000)
    except OSError as error:
        told.append(str(error))
    done += 1
    if (took := time.monotonic() - began) > 1:
        slow.append([done, round(took, 1)])
    with open("/tmp/told.new", "w") as file:
        json.dump({"done": done, "unknown": told, "slow": slow}, file)
    os.rename("/tmp/told.new", "/tmp/told")
    time.sleep(0.005)
"""


async def told(room: GroupRoom) -> dict:
    return json.loads((await room.run("a: cat /tmp/told", user="root")).output)


async def main() -> int:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("--captures", type=int, default=12)
    ask.add_argument("--copies", type=int, default=4, help="of each capture, at the same time")
    given = ask.parse_args()
    login = (os.environ["ROOM_USER"], os.environ["ROOM_TOKEN"])
    shape = Shape(memory=256 << 20, command=["sleep"], args=["infinity"])
    one = VirtaxEngine(shape, credentials=login, at_once=2 * given.copies + 4)
    engine = ApartEngine(one, {"a": {}, "b": {}}, at_once=2 * given.copies + 2)
    faults: list[str] = []
    waited, questions = 0, 0

    async def check(moment, at: str) -> None:
        nonlocal waited, questions
        copy = await engine.open(moment)
        try:
            first = await told(copy)
            await asyncio.sleep(3)
            then = await told(copy)
        finally:
            await copy.close()
        waited += len(first["slow"]) > 0
        questions += then["done"] - first["done"]
        if then["unknown"]:
            faults.append(f"{at}: told {len(then['unknown'])} times: {then['unknown'][0]}")
        if late := [took for number, took in then["slow"] if number > first["done"] + 1]:
            faults.append(f"{at}: an answer took {max(late)} s after the copy was handed over")
        if then["done"] <= first["done"] + 10:
            faults.append(f"{at}: it stands still, {then['done'] - first['done']} answers in 3 s")

    try:
        original = await engine.start(os.environ["ROOM_IMAGE"])
        await original.run(
            f"a: setsid -f python3 -c {shlex.quote(ASK)} > /tmp/log 2>&1 < /dev/null", user="root"
        )
        await asyncio.sleep(2)
        began = time.monotonic()
        for number in range(given.captures):
            await original.hold()
            moment = await original.save(f"names-{number}")
            await original.go()
            names = [f"capture {number} copy {copy}" for copy in range(given.copies)]
            await asyncio.gather(*(check(moment, name) for name in names))
            await engine.drop(moment)
        await original.close()
    finally:
        await one.close()
    took, copies = time.monotonic() - began, given.captures * given.copies
    print(f"{copies} copies in {took:.0f} s, {questions:,} answers after the handover")
    print(f"{waited} of them first had to ask again for a question that was lost at the instant")
    print("\n".join([f"faults: {len(faults)}", *faults]))
    return int(bool(faults))


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
