"""Is a group really captured at one instant, and does a copy of it go on, alone?

Three machines count together. Each sends numbered messages to the next one over one TCP connection that
stays open, hundreds a second. Every message carries a fresh random token. Again and again the group is
captured in the middle of that, and each capture is opened twice. Checked in every copy:

  one instant   Suppose a machine was captured later than the one that sends to it. Then it has messages that
                its sender, in the copy, has not sent yet. The sender sends them again under the same numbers,
                and TCP throws them away as old, without a word. But the tokens are new, so for these numbers
                the two ends remember different ones.
  goes on       every connection stays open, and its numbers go on without a gap
  alone         a copy reaches neither the outside nor the machines it was copied from. With --own-network
                they all have the same addresses at the same time, so a message that went astray would show
                as a gap or as another token. There it must also not reach a door that this script opens on
                the host, and get no answer for a name of the internet

`--careless` captures the machines one after another while they run. It must find
messages that were never sent, or the check is blind.

Needs Virtax, and the image of incidents/failover (it only uses its Python): scripts/room-image.sh.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shlex
import statistics
import time

from turning_point.engine import EngineError, Moment
from turning_point.engine.apart import ApartEngine
from turning_point.engine.group import GroupEngine, GroupRoom, address_of
from turning_point.engine.virtax import Shape, VirtaxEngine

NAMES = ("a", "b", "c")

COUNTER = r"""
import json, os, socket, struct, sys, threading, time
following = sys.argv[1]
now = {"gaps": 0, "received": 0, "broken": None}
sent, got = {}, {}
server = socket.create_server(("", 7000))

def note(where, number, token):
    where[number] = token
    where.pop(number - 60000, None)

def listen():
    link, _ = server.accept()
    stream = link.makefile("rb")
    while len(whole := stream.read(16)) == 16:
        number, token = struct.unpack("!QQ", whole)
        now["gaps"] += number != now["received"] + 1
        now["received"] = number
        note(got, number, token)
    now["broken"] = "the sender hung up"

def send():
    while True:
        try:
            link = socket.create_connection((following, 7000), 2)
            break
        except OSError:
            time.sleep(0.1)
    link.settimeout(None)
    number = 0
    while True:
        number += 1
        token = struct.unpack("!Q", os.urandom(8))[0]
        note(sent, number, token)
        link.sendall(struct.pack("!QQ", number, token))
        time.sleep(0.002)

def tell():
    door = socket.create_server(("", 7001))
    while True:
        link, _ = door.accept()
        with link:
            try:
                link.sendall(json.dumps(now | {"sent": dict(sent), "got": dict(got)}).encode())
            except OSError:
                pass  # whoever only tests whether we can be reached hangs up at once

threading.Thread(target=listen).start()
threading.Thread(target=tell).start()
send()
"""

LOOK = r"""
import json, socket, sys
def ask(name):
    with socket.create_connection((name, 7001), 15) as link, link.makefile() as stream:
        return json.load(stream)
here, before = ask("127.0.0.1"), ask(sys.argv[1])
both = here["got"].keys() & before["sent"].keys()
other = sum(here["got"][one] != before["sent"][one] for one in both)
kept = {one: here[one] for one in ("gaps", "received", "broken")}
print(json.dumps(kept | {"compared": len(both), "other_token": other}))
"""

REACH = "python3 -c 'import socket, sys; socket.create_connection((sys.argv[1], int(sys.argv[2])), 2)'"
GATEWAY = """python3 -c 'print(next(l.split()[1] for l in open("/etc/resolv.conf") if l[:4] == "name"))'"""
DOOR = 7002
NEXT = dict(zip(NAMES, (*NAMES[1:], NAMES[0]), strict=True))
BEFORE = {there: here for here, there in NEXT.items()}


async def looked(room: GroupRoom) -> dict[str, dict]:
    done = {}
    for name in NAMES:
        for left in reversed(range(3)):
            command = f"python3 -c {shlex.quote(LOOK)} {BEFORE[name]} 2>&1 | tail -n 1"
            answer = await room.run(f"{name}: {command}", user="root")
            if answer.output.startswith("{"):
                break
            if not left:
                raise EngineError(f"{name} does not answer: {answer.output}")
        done[name] = json.loads(answer.output)
    return done


async def reached(room: GroupRoom, address: str, port: int) -> list[str]:
    """Which machines of the group can connect there."""
    tries = [room.run(f"{name}: {REACH} {address} {port}", user="root") for name in NAMES]
    return [name for name, done in zip(NAMES, await asyncio.gather(*tries), strict=True) if done.code == 0]


async def main() -> int:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("--captures", type=int, default=10)
    ask.add_argument("--careless", action="store_true", help="do not hold the machines: faults are expected")
    ask.add_argument(
        "--own-network",
        action="store_true",
        help="copy the network too, with its addresses; needs the patches in virtax-patch/",
    )
    given = ask.parse_args()
    login = (os.environ["ROOM_USER"], os.environ["ROOM_TOKEN"])
    shape = Shape(memory=256 << 20, command=["sleep"], args=["infinity"])
    one = VirtaxEngine(shape, credentials=login, at_once=9)
    make = ApartEngine if given.own_network else GroupEngine
    engine = make(one, {name: {} for name in NAMES}, at_once=9)
    faults: list[str] = []
    still, opened, compared, never_sent = [], [], 0, 0

    async def check(moment: Moment, at: str) -> None:
        nonlocal compared, never_sent
        began = time.monotonic()
        copy = await engine.open(moment)
        opened.append(time.monotonic() - began)
        try:
            # Whoever sent while a copy was not yet joined tries again later and later. The control breaks
            # connections for good, so nobody waits for them there.
            first, limit = await looked(copy), time.monotonic() + (0 if given.careless else 30)
            await asyncio.sleep(1)
            then = await looked(copy)
            while time.monotonic() < limit and any(
                then[name]["received"] <= first[name]["received"] for name in NAMES
            ):
                await asyncio.sleep(1)
                then = await looked(copy)
            for name in NAMES:
                link, seen = f"{at}, {BEFORE[name]} to {name}", then[name]
                compared += seen["compared"]
                never_sent += bool(seen["other_token"])
                if seen["other_token"]:
                    faults.append(f"{link}: {seen['other_token']} messages that its sender never sent")
                if seen["gaps"] or seen["broken"]:
                    faults.append(f"{link}: {seen['gaps']} gaps, {seen['broken'] or 'still open'}")
                if seen["received"] <= first[name]["received"]:
                    faults.append(f"{link}: it does not go on")
            elsewhere = [("the outside", "1.1.1.1", 53)]
            if given.own_network:
                gateway = (await copy.run(f"a: {GATEWAY}", user="root")).output.strip()
                elsewhere += [("the host", address, DOOR) for address in {gateway, host} if address]
                if not (await copy.run("a: timeout 8 getent hosts example.com", user="root")).code:
                    faults.append(f"{at}: a name of the internet is answered")
            else:
                elsewhere.append(("the original", outer, 7001))
            for where, address, port in elsewhere:
                if names := await reached(copy, address, port):
                    faults.append(f"{at}: {where} answers {', '.join(names)}")
        finally:
            await copy.close()

    async def hang_up(_, writer: asyncio.StreamWriter) -> None:
        writer.close()

    host = os.environ.get("VIRTAX_API", "").removeprefix("https://").split(":")[0]
    door = await asyncio.start_server(hang_up, "0.0.0.0", DOOR)
    try:
        if given.own_network and host:
            # If the door did not work, nobody could reach it, and that would prove nothing.
            (await asyncio.open_connection(host, DOOR))[1].close()
        original = await engine.start(os.environ["ROOM_IMAGE"])
        for name in NAMES:
            count = f"python3 -c {shlex.quote(COUNTER)} {NEXT[name]}"
            await original.run(f"{name}: setsid -f {count} > /tmp/log 2>&1 < /dev/null", user="root")
        await asyncio.sleep(2)
        outer = address_of(await one.client.machine.get(original.rooms["a"].id))
        if await reached(original, outer, 7001) != list(NAMES):
            raise EngineError("the original does not answer its own group, so a copy proves nothing there")
        for number in range(given.captures):
            began = time.monotonic()
            if given.careless:
                parts = {name: await room.save(f"count-{number}") for name, room in original.rooms.items()}
                moment = Moment("careless", "careless", handle=parts)
            else:
                await original.hold()
                moment = await original.save(f"count-{number}")
                await original.go()
            still.append(time.monotonic() - began)
            await asyncio.gather(*(check(moment, f"capture {number} copy {copy}") for copy in (1, 2)))
            await engine.drop(moment)
        await original.close()
    finally:
        door.close()
        await one.close()
    print(f"{given.captures} captures of three machines, {len(opened)} copies, {3 * len(opened)} connections")
    print(f"{compared:,} messages compared at both ends")
    if not given.careless:
        print(f"the originals stood still: {statistics.median(still):.2f} s, at most {max(still):.2f} s")
    print(f"a copy was ready after {statistics.median(opened):.1f} s (median)")
    print("\n".join([f"faults: {len(faults)}", *faults]))
    return int(not never_sent if given.careless else bool(faults))


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
