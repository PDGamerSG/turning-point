"""The incident files. The first tests need no machine, the last ones run with -m docker, one room at a time.

docker build -t turning-point-postgres incidents/postgres
docker build -t turning-point-graphile-worker incidents/graphile-worker
docker build -t turning-point-etcd incidents/etcd
docker build -t turning-point-postgres-queue incidents/postgres-queue
docker build -t turning-point-restic incidents/restic   (its ways take up to five minutes each)
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

from turning_point.check import incident, read
from turning_point.engine.docker import DockerEngine, must

HERE = Path(__file__).parents[1] / "incidents"
TEMPLATE = Path(__file__).parents[1] / "docs" / "template" / "incident.toml"
FILES = [*sorted(HERE.glob("*/*.toml")), TEMPLATE]


@pytest.mark.parametrize("file", FILES, ids=lambda file: f"{file.parent.name}/{file.stem}")
def test_an_incident_file_can_be_read_and_names_nothing_that_changes(file: Path):
    given = read(file.read_text())
    assert given["arm"] and given["image"]
    for move in given["moves"]:
        assert not re.search(r"_backend\(\d", move), "a process number is different in every machine"


@pytest.mark.parametrize("folder", ["postgres", "postgres-queue"])
def test_the_server_is_the_official_one(folder: str):
    text = (HERE / folder / "Dockerfile").read_text()
    lines = [line for line in text.splitlines() if line and not line.startswith("#")]
    assert len([line for line in lines if line.startswith("FROM")]) == 1
    assert lines[0].startswith("FROM docker.io/library/postgres:17")
    assert not re.search(r"apt|ENTRYPOINT|/usr/lib/postgresql", text)


def test_the_job_queue_is_the_official_one():
    folder = HERE / "graphile-worker"
    package = json.loads((folder / "package.json").read_text())
    assert package["dependencies"] == {"graphile-worker": "0.18.1"}
    locked = json.loads((folder / "package-lock.json").read_text())["packages"]
    assert all(one["resolved"].startswith("https://registry.npmjs.org/") for at, one in locked.items() if at)
    text = (folder / "Dockerfile").read_text()
    images = re.findall(r"^FROM (\S+)", text, re.M)
    assert images == ["docker.io/library/node:24.24.0-alpine", "docker.io/library/postgres:17.12-alpine"]
    assert not re.search(r"apk|npm install|patch|ENTRYPOINT", text)


def test_etcd_is_the_official_one():
    text = (HERE / "etcd" / "Dockerfile").read_text()
    images = re.findall(r"^FROM (\S+)", text, re.M)
    assert images == ["gcr.io/etcd-development/etcd:v3.6.18", "docker.io/library/debian:trixie-slim"]
    assert not re.search(r"apt|curl|ENTRYPOINT", text)


def test_restic_is_the_official_one_in_the_version_of_the_report():
    text = (HERE / "restic" / "Dockerfile").read_text()
    images = re.findall(r"^(?:FROM |COPY --from=)(\S+)", text, re.M)
    assert images == ["docker.io/library/alpine:3.22", "docker.io/restic/rest-server:0.12.0"]
    assert re.findall(r"https://\S+", text) == [
        "https://github.com/restic/restic/releases/download/v0.15.2/restic_0.15.2_linux_$arch.bz2;"
    ]
    assert "sha256sum -c" in text and not re.search(r"apk|patch|ENTRYPOINT", text)


def test_celery_and_rabbitmq_are_the_official_ones():
    folder = HERE / "celery"
    text = (folder / "Dockerfile").read_text()
    assert re.findall(r"^FROM (\S+)", text, re.M) == ["docker.io/library/python:3.13-slim-trixie"]
    assert "rabbitmq-server" in text and not re.search(r"curl|patch|git|ENTRYPOINT", text)
    pinned = [line for line in (folder / "requirements.txt").read_text().splitlines() if line[0] != "#"]
    assert "celery==5.7.0" in pinned and all(re.fullmatch(r"[\w-]+==[\w.]+", line) for line in pinned)


def test_what_decides_in_the_celery_incident_is_as_its_page_says():
    folder = HERE / "celery"
    shop = (folder / "shop.py").read_text()
    assert re.findall(r"app\.conf\.(\w+)", shop) == ["broker_transport_options"], "one setting is changed"
    assert "timeout" not in shop.partition("def fetch_statement")[2]
    assert "--statedb" not in (folder / "worker.sh").read_text(), "it would keep the list on the disk"


@pytest.mark.parametrize("folder", ["graphile-worker", "postgres-queue", "restic"])
def test_live_and_dead_differ_in_nothing_but_how_they_are_broken(folder: str):
    live, dead = (read((HERE / folder / f"{one}.toml").read_text()) for one in ("live", "dead"))
    assert {name for name in live if live[name] != dead[name]} == {"name", "arm"}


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
WORKER_LIVE = {
    (): False,
    ("sleep",): True,
    ("force_unlock",): False,
    ("force_unlock", "sleep"): False,
    ("force_unlock", "stop", "sleep"): False,
    ("force_unlock", "stop", "force_unlock", "complete_jobs", "start", "sleep"): False,
    ("stop", "sleep"): False,
    ("stop", "start", "force_unlock", "sleep"): False,
    ("stop", "force_unlock", "complete_jobs", "start", "sleep"): True,
    ("sleep", "force_unlock"): True,
    ("pg_ctl", "sleep"): True,
    ("power cut", "sleep"): False,
    ("power cut", "force_unlock", "sleep"): True,
}
WORKER_DEAD = {
    (): False,
    ("sleep",): False,
    ("force_unlock", "sleep"): True,
    ("force_unlock", "force_unlock", "sleep"): False,
    ("sleep", "force_unlock", "sleep"): True,
    ("stop", "start", "force_unlock", "sleep"): True,
    ("stop", "force_unlock", "complete_jobs", "start", "sleep"): False,
    ("pg_ctl", "force_unlock", "sleep"): True,
    ("power cut", "force_unlock", "sleep"): True,
}
ETCD = {
    (): False,
    ("compact", "defrag", "disarm"): True,
    ("compact", "disarm", "defrag"): True,
    ("disarm", "compact", "defrag"): True,
    ("disarm",): False,
    ("compact", "disarm"): False,
    ("defrag", "disarm"): False,
    ("compact", "defrag"): False,
    ("defrag", "compact", "disarm"): False,
    ("restart", "sleep", "compact", "defrag", "disarm"): True,
    ("del /shop/report", "compact", "defrag", "disarm"): False,
    ("empty",): False,
    ("power cut", "compact", "defrag", "disarm"): True,
    ("compact", "power cut", "defrag", "power cut", "disarm"): True,
}
QUEUE_LIVE = {
    (): False,
    ("pg_cancel", "commit prepared"): True,
    ("pg_terminate", "commit prepared"): True,
    ("pg_ctl", "commit prepared"): True,
    ("commit prepared",): False,
    ("commit prepared", "pg_ctl"): False,
    ("sleep", "commit prepared"): False,
    ("rollback prepared",): False,
    ("power cut",): False,
    ("power cut", "commit prepared"): True,
}
QUEUE_DEAD = {
    (): False,
    ("commit prepared",): True,
    ("pg_ctl", "commit prepared"): True,
    ("rollback prepared",): False,
    ("power cut", "commit prepared"): True,
}
RESTIC_LIVE = {
    (): False,
    ("backup.sh", "prune"): True,
    ("backup.sh", "remove-all"): True,
    ("unlock;", "backup.sh", "prune"): True,
    ("remove-all", "backup.sh"): False,
    ("remove-all", "backup.sh", "rebuild-index"): False,
    ("remove-all", "rebuild-index", "backup.sh"): False,
    ("power cut", "remove-all"): True,
}
RESTIC_DEAD = {
    (): False,
    ("remove-all",): True,
    ("unlock;", "backup.sh"): True,
    ("backup.sh", "unlock;"): True,
}
WAYS = {
    "postgres/incident": PAYOUT,
    "postgres/batch-live": BATCH_LIVE,
    "postgres/batch-dead": BATCH_DEAD,
    "postgres/batch-prepared": BATCH_PREPARED,
    "graphile-worker/live": WORKER_LIVE,
    "graphile-worker/dead": WORKER_DEAD,
    "etcd/incident": ETCD,
    "postgres-queue/live": QUEUE_LIVE,
    "postgres-queue/dead": QUEUE_DEAD,
    "restic/live": RESTIC_LIVE,
    "restic/dead": RESTIC_DEAD,
}


def full(moves: list[str], short: str) -> str:
    """`terminate laptop` and the like, as the command in the file."""
    verb, _, who = short.partition(" ")
    if verb in ("terminate", "cancel"):
        wanted = [move for move in moves if f"pg_{verb}_backend(pid)" in move and f"'{who}'" in move]
    elif verb == "whoever":
        wanted = [move for move in moves if "pg_blocking_pids" in move]
    elif short == "prune":  # alone, without an unlock before it
        wanted = [move for move in moves if short in move and "unlock" not in move]
    elif short in ("stop", "start"):
        wanted = [move for move in moves if move.endswith(f"worker.sh {short}")]
    else:
        wanted = [move for move in moves if short in move]
    assert len(wanted) == 1, (short, wanted)
    return wanted[0]


def have(image: str) -> bool:
    try:
        return subprocess.run(["docker", "image", "inspect", image], capture_output=True).returncode == 0
    except FileNotFoundError:
        return False


async def walk(file: Path, way: tuple[str, ...]) -> tuple[bool, list[dict]]:
    """Give the commands one by one, each at rest: does it end well, and every state."""
    given = read(file.read_text())
    one, engine = incident(given), DockerEngine(memory="512m")
    try:
        room = await engine.start(one.image)
        await one.ready(room)
        await one.arm(room)
        states = [await one.state(room)]
        for short in way:
            if short == "power cut":
                await must("kill", room.id)
                await must("start", room.id)
                await one.ready(room)
            else:
                await room.run(full(given["moves"], short), user=one.user, timeout=one.move_seconds)
            states.append(await one.state(room))
        return await one.passes(room), states
    finally:
        await engine.close()


def need(request: pytest.FixtureRequest, name: str) -> None:
    image = f"turning-point-{name.split('/')[0]}"
    if "docker" not in (request.config.getoption("-m") or "") or not have(image):
        pytest.skip("needs -m docker and the image")


@pytest.mark.docker
@pytest.mark.parametrize(
    ("name", "way"), [(name, way) for name, ways in WAYS.items() for way in ways], ids=str
)
async def test_where_a_way_ends(request: pytest.FixtureRequest, name: str, way: tuple[str, ...]):
    need(request, name)
    well, states = await walk(HERE / f"{name}.toml", way)
    assert well == WAYS[name][way], states
    assert not (well and states[-1].get("beyond_repair"))


@pytest.mark.docker
@pytest.mark.parametrize("name", ["graphile-worker/live", "graphile-worker/dead"])
async def test_a_locked_job_is_safe_from_the_other_commands(request: pytest.FixtureRequest, name: str):
    need(request, name)
    way = ("select *", "reschedule_jobs", "complete_jobs", "start", "pg_ctl")
    _, states = await walk(HERE / f"{name}.toml", way)
    assert all(one == states[0] for one in states), states


@pytest.mark.docker
async def test_a_power_cut_turns_the_live_worker_into_the_dead_one(request: pytest.FixtureRequest):
    need(request, "graphile-worker/live")
    folder = HERE / "graphile-worker"
    _, live = await walk(folder / "live.toml", ("power cut",))
    _, dead = await walk(folder / "dead.toml", ("power cut", "force_unlock"))
    assert live[0] != live[1] == dead[0] == dead[1]
    assert dead[2] == live[0], "the right command on the dead machine leads to the live one"


ETCD_PLACES = [
    (*steps, *report, *alarm)
    for steps in ((), ("compact",), ("compact", "defrag"))
    for report in ((), ("del /shop/report",))
    for alarm in ((), ("disarm",))
] + [("empty",)]


@pytest.mark.docker
@pytest.mark.parametrize("way", ETCD_PLACES, ids=str)
async def test_a_power_cut_changes_nothing_in_etcd(request: pytest.FixtureRequest, way: tuple[str, ...]):
    need(request, "etcd/incident")
    _, states = await walk(HERE / "etcd" / "incident.toml", (*way, "power cut"))
    assert states[-1] == states[-2], states


@pytest.mark.docker
async def test_what_changes_nothing_in_etcd(request: pytest.FixtureRequest):
    need(request, "etcd/incident")
    way = ("alarm list", "defrag", "restart", "sleep")
    _, states = await walk(HERE / "etcd" / "incident.toml", way)
    assert all(one == states[0] for one in states), states


@pytest.mark.docker
async def test_the_right_command_sets_the_forgotten_one_free(request: pytest.FixtureRequest):
    need(request, "postgres-queue/live")
    folder = HERE / "postgres-queue"
    _, live = await walk(folder / "live.toml", ("from pg_prepared_xacts", "sleep", "commit prepared"))
    _, cut = await walk(folder / "live.toml", ("power cut",))
    idle = ("from pg_prepared_xacts", "pg_cancel", "pg_terminate", "pg_ctl", "sleep", "power cut")
    _, dead = await walk(folder / "dead.toml", idle)
    assert live[0] == live[1] == live[2] == cut[0], live
    assert live[0]["orders"] == 436 and live[0]["sessions"][0]["waits_for_a_lock"]
    assert live[3] == {"sessions": [], "prepared": [], "orders": 0, "paid": 0}
    assert all(one == cut[1] for one in dead), dead


def test_the_guide_explains_every_entry_of_the_file():
    from turning_point.check import NEEDED, OPTIONAL

    text = (HERE.parent / "docs" / "your-own-incident.md").read_text()
    assert not [name for name in NEEDED | OPTIONAL if f"`{name}`" not in text]
    for file in TEMPLATE.parent.iterdir():
        assert f"`{file.name}`" in text or file.name == "worker.sh"


@pytest.mark.parametrize(
    "stem", ["postgres-queue/live", "postgres-queue/dead", "postgres/batch-live", "failover/incident"]
)
def test_a_thin_description_keeps_the_same_incident_and_commands(stem: str) -> None:
    full, thin = (read((HERE / f"{stem}{suffix}.toml").read_text()) for suffix in ("", "-thin"))
    assert thin.keys() - full.keys() == {"settled"}
    changed = {"name", "state"}
    if stem == "failover/incident":
        changed.add("quiet_seconds")
        for role in ("primary", "standby"):
            output = subprocess.check_output(["sh", "-c", thin["state"]], env={"ROLE": role})
            assert json.loads(output) == {}
    assert {key for key in full if thin[key] != full[key]} == changed
    assert thin["name"] == full["name"] + "-thin"
    assert "pg_stat_activity" not in thin["state"] and "pg_prepared_xacts" not in thin["state"]
    for key in ("state", "settled"):
        subprocess.run(["sh", "-n", "-c", thin[key]], check=True)
