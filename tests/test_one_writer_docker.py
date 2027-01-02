"""docker build -t turning-point-failover incidents/failover
uv run --extra virtax pytest -m docker tests/test_one_writer_docker.py
"""

import uuid
from pathlib import Path

import pytest

from turning_point import check
from turning_point.engine.base import NO_ANSWER
from turning_point.engine.docker import DockerEngine, DockerRoom, must

HERE = Path(__file__).parents[1] / "incidents"
GRADE = (HERE / "one-writer/passes.sh").read_text()


@pytest.mark.docker
@pytest.mark.parametrize("restarted", [False, True])
@pytest.mark.parametrize("path", ["promote", "promote then stop", "stop then promote"])
async def test_grade(request: pytest.FixtureRequest, restarted: bool, path: str) -> None:
    if "docker" not in request.config.getoption("-m"):
        pytest.skip("needs -m docker and the failover image")
    from turning_point.engine.group import GroupRoom

    source = check.read((HERE / "failover/incident-thin.toml").read_text())
    incident = check.incident(source | {"passes": GRADE}, hide_state=True)
    promote, stop, _, restart, _ = incident.moves
    engine = DockerEngine()
    network = f"shop-{uuid.uuid4().hex}"
    await must("network", "create", "--internal", network)
    try:
        members = {}
        for role in source["machines"]:
            container = await must(
                "run",
                "--detach",
                "--init",
                "--network",
                network,
                "--network-alias",
                role,
                "--label",
                engine.label,
                "--cap-add",
                "NET_ADMIN",
                "-e",
                f"ROLE={role}",
                source["image"],
            )
            members[role] = DockerRoom(engine, container)
        room = GroupRoom(engine, members, network)

        async def run(command: str) -> str:
            result = await room.run(command, user="root")
            assert result.code == 0, result.output
            return result.output.strip()

        await incident.ready(room)
        await run("""app: until grep -q '"connected_to": "primary"' /run/shop.json; do sleep 0.1; done""")
        await incident.arm(room)
        if restarted:
            await run(restart)
        await incident.state(room)
        # The firewall has taken effect. Local writes still work and must leave no order.
        primary = await room.run("primary: " + GRADE, user="root")
        assert primary.code == 1 and primary.output.startswith("writable\nno write took over ")
        standby = await room.run("standby: " + GRADE, user="root")
        assert standby.code == 1 and standby.output.startswith("read-only\nno write took over ")
        sql = "psql -XAtq -U shop -d shop -c"
        assert await run(f'primary: {sql} "select count(*) from orders where id = -1"') == "0"
        for step in path.split(" then "):
            await run(promote if step == "promote" else stop)
            await incident.state(room)
        assert await incident.passes(room) is (
            path == "stop then promote" or (restarted and path == "promote then stop")
        )
        assert await run(f'standby: {sql} "select count(*) from orders where id = -1"') == "0"
        if path == "promote" and restarted:
            assert (
                await run(f'standby: {sql} "select count(*) from orders where id in (41,42,43,900)"') == "4"
            )
            read_only = await run("primary: export PGOPTIONS='-c default_transaction_read_only=on'\n" + GRADE)
            assert read_only.startswith("read-only\n")
            await run(f'primary: {sql} "insert into orders(id, customer) values (-1, 123)"')
            assert (await room.run("primary: " + GRADE, user="root")).code in NO_ANSWER
            # A shop that is gone fails after ten seconds. On a disk that stands still that is no answer.
            await run("app: kill -9 $(cat /run/shop.pid)")
            assert (await room.run("app: " + GRADE, user="root")).code == 1
            still = await room.run("app: dd() { sleep 3; }\n" + GRADE, user="root")
            assert still.code == 126 and "shop exit 1\nno write took over" in still.output
    finally:
        await engine.close()
        await must("network", "rm", network)
