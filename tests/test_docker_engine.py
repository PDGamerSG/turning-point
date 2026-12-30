import shutil
import subprocess

import pytest

from turning_point.engine import EngineError, Moment
from turning_point.engine.base import TIMED_OUT
from turning_point.engine.docker import DockerEngine, DockerRoom, docker

IMAGE = "debian:trixie-slim"


def have_image() -> bool:
    if not shutil.which("docker"):
        return False
    return subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True).returncode == 0


needs_docker = pytest.mark.skipif(not have_image(), reason=f"docker or the image {IMAGE} is missing")


@pytest.fixture
def when_asked(request: pytest.FixtureRequest) -> None:
    if "docker" not in (request.config.getoption("-m") or ""):
        pytest.skip("slow: run it with -m docker")


async def test_docker_says_that_it_keeps_no_memory():
    engine = DockerEngine()
    with pytest.raises(EngineError, match="no memory"):
        await DockerRoom(engine, "any").save("now")
    with pytest.raises(EngineError, match="no memory"):
        await engine.open(Moment("m", "now"))


@pytest.mark.docker
@pytest.mark.usefixtures("when_asked")
@needs_docker
async def test_a_room_runs_commands_and_leaves_nothing_behind():
    engine = DockerEngine()
    try:
        # An image with no lasting command ends at once, which the engine must report as its own trouble.
        gone = await engine.start(IMAGE)
        with pytest.raises(EngineError):
            await must_stop(gone)
    finally:
        await engine.close()
    _, left = await docker("ps", "--all", "--quiet", "--filter", f"label={engine.label}")
    assert left.strip() == ""


async def must_stop(room: DockerRoom) -> None:
    for _ in range(20):
        await room.run("sleep 0.2", user="root")
    raise AssertionError("the container is still there")


@pytest.mark.docker
@pytest.mark.usefixtures("when_asked")
@needs_docker
async def test_codes_output_time_limit_and_pause():
    engine = DockerEngine()
    try:
        code, ident = await docker(
            "run", "--detach", "--label", engine.label, "--network", "none", IMAGE, "sleep", "600"
        )
        assert code == 0
        room = DockerRoom(engine, ident.strip())
        done = await room.run("echo out; echo err >&2; exit 3", user="root")
        assert (done.code, sorted(done.output.split())) == (3, ["err", "out"])
        assert (await room.run("sleep 5", user="root", timeout=0.3)).code == TIMED_OUT
        await room.hold()
        await room.go()
        assert (await room.run("id -un", user="nobody")).output.strip() == "nobody"
    finally:
        await engine.close()
