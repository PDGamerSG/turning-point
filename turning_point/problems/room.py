"""Talking to a room: wait for it, set it up, and run our own scripts inside it."""

from __future__ import annotations

import asyncio
import base64
import json
import time
import zlib
from pathlib import Path
from typing import Any

from turning_point.engine import EngineError, Result, Room

INSIDE = Path(__file__).with_name("inside.py").read_text()
SETUP = "/usr/bin/python3 -I -m opsroom.setup"


async def wait_ready(room: Room, seconds: float = 60) -> None:
    """Wait until every service has started. Needed after `start`, and after opening a files-only copy."""
    limit = time.monotonic() + seconds
    while time.monotonic() < limit:
        if (await room.run("test -e /run/room/ready", user="root")).code == 0:
            return
        await asyncio.sleep(0.1)
    raise EngineError("the room did not start")


async def must(room: Room, command: str, *, user: str = "root", timeout: float = 30) -> str:
    done: Result = await room.run(command, user=user, timeout=timeout)
    if done.code:
        raise EngineError(f"arming failed ({done.code}): {done.output[-600:]}")
    return done.output.strip()


def packed(text: str) -> str:
    """Shell-safe, and short enough for one command."""
    return base64.b64encode(zlib.compress(text.encode(), 9)).decode()


UNPACK = (
    "import sys,zlib,base64;sys.stdout.write(zlib.decompress(base64.b64decode(sys.stdin.read())).decode())"
)


async def set_up(room: Room, setup: dict[str, Any]) -> None:
    text = packed(json.dumps(setup))
    await must(room, f"printf %s {text} | /usr/bin/python3 -I -c '{UNPACK}' | {SETUP}", timeout=60)


async def inside(room: Room, action: str, given: dict[str, Any], *, user: str, timeout: float = 30) -> Any:
    """Run one action of inside.py in the room and return its answer."""
    program = f"{INSIDE}\nmain({action!r}, {json.dumps(json.dumps(given))})\n"
    command = f"printf %s {packed(program)} | /usr/bin/python3 -I -c '{UNPACK}' | /usr/bin/python3 -I -"
    done = await room.run(command, user=user, timeout=timeout)
    last = done.output.strip().splitlines()[-1:] or [""]
    if done.code or not last[0].startswith("{"):
        raise EngineError(f"{action} did not finish ({done.code}): {done.output[-600:]}")
    return json.loads(last[0])["answer"]


async def feed(room: Room, port: int, path: str, records: list[dict[str, Any]]) -> None:
    """Hand records to a service as `world`, which writes down what was accepted."""
    items = [{"port": port, "path": path, "record": record} for record in records]
    answer = await inside(room, "feed", {"records": items}, user="world")
    if answer["refused"]:
        raise EngineError(f"arming failed, a service refused: {answer['refused'][:3]}")


async def until(room: Room, command: str, wanted: str, seconds: float = 20) -> None:
    """Wait until a command shows that the fault is really there."""
    limit = time.monotonic() + seconds
    seen = Result(1, "")
    while time.monotonic() < limit:
        seen = await room.run(command)
        if wanted in seen.output:
            return
        await asyncio.sleep(0.1)
    raise EngineError(f"the fault never appeared; {command!r} shows: {seen.output[-300:]}")


async def crash(room: Room, service: str) -> None:
    """End a service without a goodbye, and wait until the service manager has brought it back."""
    pid = await must(room, f"svc status {service} | awk 'NR==2 {{print $3}}'")
    await must(room, f"kill -KILL {pid}")
    limit = time.monotonic() + 20
    while time.monotonic() < limit:
        now = (await must(room, f"svc status {service} | awk 'NR==2 {{print $2, $3}}'")).split()
        if now[0] == "running" and now[1] != pid:
            await until(room, f"svc logs {service} -n 1", "started, listening")
            return
        await asyncio.sleep(0.1)
    raise EngineError(f"{service} did not come back after its crash")
