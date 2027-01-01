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
messages that were never sent, or the check is blind. In either run, allow 30 seconds for TCP to
resume. A connection with several faults counts only once among the affected connections.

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
from dataclasses import asdict, dataclass
from pathlib import Path

from turning_point.engine import EngineError, Moment
from turning_point.engine.apart import ApartEngine
from turning_point.engine.group import GroupEngine, GroupRoom, address_of
from turning_point.engine.virtax import Shape, VirtaxEngine

NAMES = ("a", "b", "c")
RECOVERY_SECONDS = 30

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
other = wrong_bytes = 0
for one in both:
    difference = here["got"][one] ^ before["sent"][one]
    if difference:
        other += 1
        wrong_bytes += sum(byte != 0 for byte in difference.to_bytes(8, "big"))
kept = {one: here[one] for one in ("gaps", "received", "broken")}
print(json.dumps(kept | {"compared": len(both), "other_token": other, "wrong_bytes": wrong_bytes}))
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


@dataclass
class Counts:
    compared: int = 0
    mismatched_tokens: int = 0
    wrong_bytes: int = 0
    connections_with_wrong_bytes: int = 0
    stalls: int = 0
    affected_connections: int = 0


async def main() -> int:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("--summary", type=Path, help="write the counts as JSON")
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
    still, opened, counts = [], [], Counts()

    async def check(moment: Moment, at: str) -> None:
        began = time.monotonic()
        copy = await engine.open(moment)
        opened.append(time.monotonic() - began)
        try:
            # TCP can take several retries to recover in either arm.
            first = await looked(copy)
            limit = time.monotonic() + RECOVERY_SECONDS
            while True:
                await asyncio.sleep(1)
                then = await looked(copy)
                stalled = {name for name in NAMES if then[name]["received"] <= first[name]["received"]}
                if not stalled or time.monotonic() >= limit:
                    break
            counts.stalls += len(stalled)
            for name in NAMES:
                link, seen = f"{at}, {BEFORE[name]} to {name}", then[name]
                counts.compared += seen["compared"]
                counts.mismatched_tokens += seen["other_token"]
                counts.wrong_bytes += seen["wrong_bytes"]
                if seen["other_token"]:
                    counts.connections_with_wrong_bytes += 1
                    faults.append(
                        f"{link}: {seen['other_token']} mismatched tokens, {seen['wrong_bytes']} wrong bytes"
                    )
                if seen["gaps"] or seen["broken"]:
                    faults.append(f"{link}: {seen['gaps']} gaps, {seen['broken'] or 'still open'}")
                if name in stalled:
                    faults.append(f"{link}: stalled for {RECOVERY_SECONDS} s")
                if seen["other_token"] or seen["gaps"] or seen["broken"] or name in stalled:
                    counts.affected_connections += 1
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
    connections = len(NAMES) * len(opened)
    print(f"{given.captures} captures of three machines, {len(opened)} copies, {connections} connections")
    print(f"{counts.compared:,} tokens compared at both ends")
    print(f"wrong bytes: {counts.wrong_bytes}, mismatched tokens: {counts.mismatched_tokens}")
    print(f"connections with wrong bytes: {counts.connections_with_wrong_bytes}")
    print(f"stalls: {counts.stalls} (recovery window: {RECOVERY_SECONDS} s)")
    print(f"affected connections: {counts.affected_connections} of {connections}")
    if given.summary:
        summary = asdict(counts) | {
            "captures": given.captures,
            "copies": len(opened),
            "connections": connections,
            "paused": not given.careless,
            "own_network": given.own_network,
            "recovery_seconds": RECOVERY_SECONDS,
            "fault_records": len(faults),
        }
        given.summary.write_text(json.dumps(summary, indent=2) + "\n")
    if not given.careless:
        print(f"the originals stood still: {statistics.median(still):.2f} s, at most {max(still):.2f} s")
    print(f"a copy was ready after {statistics.median(opened):.1f} s (median)")
    print("\n".join([f"fault records: {len(faults)}", *faults]))
    return int(not counts.mismatched_tokens if given.careless else bool(faults))


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
