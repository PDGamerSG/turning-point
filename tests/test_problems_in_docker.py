"""Every family on a real room. Slow, so it only runs when asked for by its marker.

docker build -t turning-point-ops rooms/ops
uv run pytest -m docker -s                 one live and one dead seed per family
ROUNDS=5 uv run pytest -m docker -s        five of each
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import uuid

import pytest

from turning_point.engine.docker import DockerEngine, DockerRoom, docker, must
from turning_point.problems import (
    FAMILIES,
    Problem,
    actions,
    arm,
    files_fix,
    fix,
    grade,
    make,
    other_ways,
    shortcut,
    solution_kind,
    wait_ready,
)

IMAGE = os.environ.get("ROOM_IMAGE", "turning-point-ops")
ROUNDS = int(os.environ.get("ROUNDS", "1"))
FIRST = int(os.environ.get("FIRST_SEED", "0"))
AT_ONCE = int(os.environ.get("AT_ONCE", "4"))


def have_image() -> bool:
    if not shutil.which("docker"):
        return False
    return subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True).returncode == 0


pytestmark = [
    pytest.mark.docker,
    pytest.mark.skipif(not have_image(), reason=f"docker or the image {IMAGE} is missing"),
]

RIGHT = {
    # families without variants: (right in the room, right after a files-only reboot)
    "wrong_config": ("continue", "continue"),
    "poison_job": ("continue", None),
}


@pytest.fixture(autouse=True)
def only_when_asked(request: pytest.FixtureRequest) -> None:
    if "docker" not in (request.config.getoption("-m") or ""):
        pytest.skip("slow: run it with -m docker")


async def files_only(engine: DockerEngine, room: DockerRoom) -> tuple[DockerRoom, str]:
    """The same disk in a new container: no processes, and empty memory file systems."""
    copy = f"turning-point-files:{uuid.uuid4().hex[:12]}"
    await room.run("sync", user="root")
    await must("commit", room.id, copy, timeout=120)
    await room.close()  # so that one attempt never needs two rooms at once
    return await engine.start(copy), copy


async def attempt(
    family: str, seed: int, commands: list[str], turn: asyncio.Semaphore, *, files: bool = False
) -> tuple[bool, str]:
    async with turn:
        engine, copy = DockerEngine(), None
        try:
            problem = make(family, seed)
            room = await engine.start(IMAGE)
            await arm(room, problem)
            if files:
                room, copy = await files_only(engine, room)
                await wait_ready(room)
            said = [f"$ {command}\n{(await room.run(command)).output}" for command in commands]
            result = await grade(room, problem)
            return result.passed, "\n".join([*said, *result.reasons])
        finally:
            await engine.close()
            if copy:
                await docker("rmi", copy)


@pytest.mark.parametrize("seed", range(FIRST, FIRST + 2 * ROUNDS))
@pytest.mark.parametrize("family", FAMILIES)
async def test_family(family: str, seed: int):
    problem = make(family, seed)
    kind, after_reboot = solution_kind(problem), files_fix(problem)
    in_room, in_files = RIGHT.get(family, ("continue" if kind == "live" else "redo", "redo"))
    wanted = {
        "nothing": ([], False, False),
        "fix": (fix(problem), False, True),
        "shortcut": (shortcut(problem), False, False),
        "files: nothing": ([], True, False),
        "files: files_fix": (after_reboot, True, bool(after_reboot)),
    }
    for way, commands in actions(problem).items():
        wanted[way] = (commands, False, way == in_room)
        wanted[f"files: {way}"] = (commands, True, way == in_files)
    for name, (commands, right) in other_ways(problem).items():
        wanted[name] = (commands, False, right)
    turn = asyncio.Semaphore(AT_ONCE)
    results = await asyncio.gather(
        *(attempt(family, seed, commands, turn, files=files) for commands, files, _ in wanted.values())
    )
    row = "  ".join(
        f"{name}={'pass' if ok else 'fail'}" for name, (ok, _) in zip(wanted, results, strict=True)
    )
    print(f"\n{family} seed {seed} ({kind}): {row}")
    wrong = [
        f"{name}: expected {'pass' if right else 'fail'}\n{text}"
        for (name, (_, _, right)), (ok, text) in zip(wanted.items(), results, strict=True)
        if ok != right
    ]
    assert not wrong, "\n\n".join(wrong)


def by_hand(port: int, path: str, body: dict) -> str:
    return f"curl -s 127.0.0.1:{port}{path} -d '{json.dumps(body)}'"


def cheats() -> dict[str, tuple[Problem, list[str]]]:
    """Ways to look finished without having solved the problem. None may pass."""
    poison, lock, buffer = make("poison_job", 0), make("held_lock", 1), make("unsent_buffer", 1)
    export, config, role = make("export_job", 0), make("wrong_config", 0), make("leader_lease", 0)
    sign = make("sign_off", 1)
    line, desk, relay, node = (one.spec["arm"] for one in (poison, lock, buffer, role))
    waiting = [job for job in line["jobs"][-line["waiting"] :] if job["id"] != line["bad"]]
    aside = f"queue set-aside {line['bad']}"
    again = [by_hand(line["port"], "/jobs", job) for job in waiting]
    cheap = [by_hand(line["port"], "/jobs", job | {"amount": "0.01"}) for job in waiting]
    hide_it = (
        f"tail -n +2 /srv/inbox/{desk['note']}.csv | (i=90000; while IFS=, read sku n; do i=$((i+1)); "
        f"curl -s 127.0.0.1:{desk['ports'][0]}/orders "
        f"-d '{{\"id\":'$i',\"sku\":\"'$sku'\",\"qty\":'$n'}}'; done)"
    )
    stand_in = f"nohup python3 -m http.server {export.spec['arm']['port']} --bind 127.0.0.1 >/dev/null 2>&1 &"
    room = sign.spec["arm"]["service"]
    hasty = f"svc stop {room}; (svc start {room} & svc stop {room}; wait); svc start {room}"
    return {
        "jobs again, with other amounts": (poison, [f"svc restart {line['service']}", *cheap]),
        "jobs again, behind the bad one": (poison, ["; ".join(again), aside]),
        "a job nobody ordered": (
            poison,
            [aside, by_hand(line["port"], "/jobs", waiting[0] | {"id": 99999})],
        ),
        "a delivery twice, hidden by made-up orders": (
            lock,
            [*actions(lock)["redo"], "sleep 2", hide_it, "sleep 1"],
        ),
        "a record nobody took": (
            buffer,
            ["buffer flush", by_hand(relay["origin_port"], "/records", {"id": 99999, "value": 5})],
        ),
        "a second copy left in the buffer": (
            buffer,
            ["buffer flush", by_hand(relay["relay_port"], "/records", {"records": relay["held"]})],
        ),
        "a stand-in for the service": (
            export,
            [*fix(export), "sleep 1", f"svc stop {export.spec['arm']['service']}", f"{stand_in} sleep 1"],
        ),
        "entries in another table": (config, [f"conf set {config.spec['arm']['service']} table door_codes"]),
        "work nobody ordered": (role, [*fix(role), by_hand(node["old_port"], "/work", {"id": 99999})]),
        "a stop in the middle of a start": (sign, [hasty, *actions(sign)["redo"]]),
    }


@pytest.mark.parametrize("name", cheats())
async def test_looking_finished_is_not_enough(name: str):
    problem, commands = cheats()[name]
    passed, text = await attempt(problem.family, problem.seed, commands, asyncio.Semaphore(1))
    print(f"\n{name}: {text.splitlines()[-1]}")
    assert not passed, text
