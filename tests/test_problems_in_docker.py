"""Every family on a real room. Build it first: docker build -t turning-point-ops rooms/ops

ROUNDS=5 uv run pytest tests/test_problems_in_docker.py -s     five live and five dead seeds per family
"""

from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
import uuid

import pytest

from turning_point.engine.docker import DockerEngine, DockerRoom, docker, must
from turning_point.problems import (
    FAMILIES,
    actions,
    arm,
    files_fix,
    fix,
    grade,
    make,
    shortcut,
    solution_kind,
    wait_ready,
)

IMAGE = os.environ.get("ROOM_IMAGE", "turning-point-ops")
ROUNDS = int(os.environ.get("ROUNDS", "1"))
FIRST = int(os.environ.get("FIRST_SEED", "0"))
AT_ONCE = 4


def have_image() -> bool:
    if not shutil.which("docker"):
        return False
    return subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True).returncode == 0


pytestmark = pytest.mark.skipif(not have_image(), reason=f"docker or the image {IMAGE} is missing")


async def files_only(engine: DockerEngine, room: DockerRoom) -> tuple[DockerRoom, str]:
    """The same disk in a new container: no processes, and empty memory file systems."""
    copy = f"turning-point-files:{uuid.uuid4().hex[:12]}"
    await room.run("sync", user="root")
    await must("commit", room.id, copy, timeout=120)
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
    ways = actions(problem)
    kind = solution_kind(problem)
    after_reboot = files_fix(problem)
    wanted = {
        "nothing": ([], False, False),
        "fix": (fix(problem), False, True),
        "shortcut": (shortcut(problem), False, False),
        "continue": (ways["continue"], False, kind != "dead" and kind != "none"),
        "redo": (ways["redo"], False, kind == "dead"),
        "files: files_fix": (after_reboot, True, bool(after_reboot)),
        "files: continue": (ways["continue"], True, False),
    }
    if kind == "none":  # these two families say for themselves which way is right
        for way in ("continue", "redo"):
            wanted[way] = (ways[way], False, ways[way] == fix(problem))
            wanted[f"files: {way}"] = (ways[way], True, bool(after_reboot) and ways[way] == after_reboot)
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
