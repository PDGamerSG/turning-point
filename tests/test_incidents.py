"""The incident files. The first tests need no machine, the last ones run with -m docker, one room at a time.

docker build -t turning-point-postgres incidents/postgres
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

from turning_point.check import incident, read
from turning_point.engine.docker import DockerEngine, must

HERE = Path(__file__).parents[1] / "incidents"
FILES = sorted(HERE.glob("*/*.toml"))


@pytest.mark.parametrize("file", FILES, ids=lambda file: f"{file.parent.name}/{file.stem}")
def test_an_incident_file_can_be_read_and_names_nothing_that_changes(file: Path):
    given = read(file.read_text())
    assert given["arm"] and given["image"]
    for move in given["moves"]:
        assert not re.search(r"_backend\(\d", move), "a process number is different in every machine"


def test_the_server_is_the_official_one():
    text = (HERE / "postgres" / "Dockerfile").read_text()
    lines = [line for line in text.splitlines() if line and not line.startswith("#")]
    assert len([line for line in lines if line.startswith("FROM")]) == 1
    assert lines[0].startswith("FROM docker.io/library/postgres:17")
    assert not re.search(r"apt|ENTRYPOINT|/usr/lib/postgresql", text)


PAYOUT = {
    # moves by a word that only they contain: does the incident end well?
    (): False,
    ("terminate laptop",): True,
    ("cancel laptop",): False,
    ("terminate payouts",): False,
    ("terminate payouts", "terminate laptop"): False,
    ("terminate payouts", "terminate laptop", "payouts.sh"): False,
    ("cancel payouts", "terminate laptop", "payouts.sh"): False,
    ("whoever blocks shop", "terminate laptop", "payouts.sh"): False,
    ("pg_ctl",): False,
    ("pg_ctl", "payouts.sh"): False,
    ("payouts.sh", "terminate laptop"): True,
    ("terminate laptop", "payouts.sh"): True,
    ("power cut",): False,
    ("power cut", "payouts.sh"): False,
}


BATCH_LIVE = {
    (): False,
    ("terminate console",): True,
    ("cancel console",): False,
    ("terminate batch",): False,
    ("run.sh",): False,
    ("run.sh", "terminate console"): False,
    ("terminate console", "run.sh"): False,
    ("run.sh", "run.sh", "terminate batch", "terminate console", "run.sh"): True,
    ("terminate batch", "terminate console", "run.sh"): True,
    ("pg_ctl",): False,
    ("pg_ctl", "run.sh"): True,
    ("power cut",): False,
    ("power cut", "run.sh"): True,
}
BATCH_DEAD = {
    (): False,
    ("terminate console",): False,
    ("terminate console", "run.sh"): True,
    ("run.sh", "terminate console"): True,
    ("terminate batch", "terminate console", "run.sh"): True,
    ("power cut", "run.sh"): True,
}
BATCH_PREPARED = {
    (): False,
    ("terminate console",): False,
    ("commit prepared",): True,
    ("rollback prepared",): False,
    ("rollback prepared", "run.sh", "commit prepared"): True,
    ("run.sh", "commit prepared"): False,
    ("run.sh", "commit prepared", "commit prepared"): False,
    ("run.sh", "commit prepared", "rollback prepared"): True,
    ("pg_ctl",): False,
    ("pg_ctl", "commit prepared"): True,
    ("power cut",): False,
    ("power cut", "commit prepared"): True,
}
WAYS = {
    "incident": PAYOUT,
    "batch-live": BATCH_LIVE,
    "batch-dead": BATCH_DEAD,
    "batch-prepared": BATCH_PREPARED,
}


def full(moves: list[str], short: str) -> str:
    """`terminate laptop` and the like, as the command in the file."""
    verb, _, who = short.partition(" ")
    if verb in ("terminate", "cancel"):
        wanted = [move for move in moves if f"pg_{verb}_backend(pid)" in move and f"'{who}'" in move]
    elif verb == "whoever":
        wanted = [move for move in moves if "pg_blocking_pids" in move]
    else:
        wanted = [move for move in moves if short in move]
    assert len(wanted) == 1, (short, wanted)
    return wanted[0]


def have(image: str) -> bool:
    try:
        return subprocess.run(["docker", "image", "inspect", image], capture_output=True).returncode == 0
    except FileNotFoundError:
        return False


async def ends_well(file: Path, way: tuple[str, ...]) -> tuple[bool, dict]:
    given = read(file.read_text())
    one, engine = incident(given), DockerEngine(memory="512m")
    try:
        room = await engine.start(one.image)
        await one.ready(room)
        await one.arm(room)
        for short in way:
            if short == "power cut":
                await must("kill", room.id)
                await must("start", room.id)
                await one.ready(room)
            else:
                await room.run(full(given["moves"], short), user=one.user)
        state = await one.state(room)
        assert await one.state(room) == state
        return await one.passes(room), state
    finally:
        await engine.close()


@pytest.mark.docker
@pytest.mark.parametrize(
    ("name", "way"), [(name, way) for name, ways in WAYS.items() for way in ways], ids=str
)
async def test_where_a_way_ends(request: pytest.FixtureRequest, name: str, way: tuple[str, ...]):
    if "docker" not in (request.config.getoption("-m") or "") or not have("turning-point-postgres"):
        pytest.skip("needs -m docker and the image")
    well, state = await ends_well(HERE / "postgres" / f"{name}.toml", way)
    assert well == WAYS[name][way], state
    assert not (well and state.get("beyond_repair"))
