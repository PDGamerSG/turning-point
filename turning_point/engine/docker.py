"""Rooms as Docker containers, for local work. Docker keeps no memory, so there are no moments here."""

from __future__ import annotations

import asyncio
import contextlib
import time
import uuid
from typing import NoReturn

from .base import TIMED_OUT, EngineError, Keep, Moment, Result, ended, shorten

LABEL = "turning-point-run"
NO_MEMORY = "Docker keeps no memory, so a room cannot be saved or copied. Use the Virtax engine."
MEMORY_FOLDERS = ("/run", "/tmp")  # as in a microVM, these are empty after a fresh boot


async def docker(*words: str, timeout: float = 60, apart: bool = False) -> tuple[int, str]:
    """One docker command, with stdout and stderr joined. With `apart` stderr is told only if it failed."""
    process = await asyncio.create_subprocess_exec(
        "docker",
        *words,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE if apart else asyncio.subprocess.STDOUT,
    )
    try:
        async with asyncio.timeout(timeout):
            out, errors = await process.communicate()
    finally:
        if process.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                process.kill()
            await process.wait()
    code = process.returncode or 0
    return code, (out + errors if code and errors else out).decode(errors="replace")


async def must(*words: str, timeout: float = 60) -> str:
    try:
        # Docker also writes to stderr when all is well, for example while it fetches an image.
        code, text = await docker(*words, timeout=timeout, apart=True)
    except TimeoutError as error:
        raise EngineError(f"docker {words[0]}: no answer in {timeout:.0f} s") from error
    except FileNotFoundError as error:
        raise EngineError("docker is not installed") from error
    if code:
        raise EngineError(f"docker {words[0]}: {text.strip()}")
    return text.strip()


class DockerRoom:
    def __init__(self, engine: DockerEngine, container: str) -> None:
        self.engine, self.id = engine, container

    async def run(self, command: str, *, user: str = "ops", timeout: float = 20) -> Result:
        # `timeout` runs inside: killing the docker client would leave the command running.
        inside = ["timeout", "-k", "1", f"{timeout:g}", "sh", "-c", command]
        began = time.monotonic()
        try:
            code, text = await docker("exec", "--user", user, self.id, *inside, timeout=timeout + 10)
        except TimeoutError:
            return Result(TIMED_OUT, "")
        if code and not await self.alive():
            raise EngineError(f"run: the container is gone: {text.strip()}")
        return Result(ended(code, time.monotonic() - began, timeout), shorten(text))

    async def alive(self) -> bool:
        code, text = await docker("inspect", "--format", "{{.State.Running}}", self.id)
        return code == 0 and text.strip() == "true"

    async def save(self, label: str) -> Moment:
        raise EngineError(NO_MEMORY)

    async def hold(self) -> None:
        await must("pause", self.id)

    async def go(self) -> None:
        await must("unpause", self.id)

    async def cut(self) -> None:
        """The power fails and comes back: the disk stays, the memory is gone, and nobody was told."""
        await must("kill", self.id)
        await must("start", self.id)

    async def close(self) -> None:
        await docker("rm", "--force", "--volumes", self.id)


class DockerEngine:
    """Every container carries this engine's own label, and `close` removes only those."""

    def __init__(self, *, memory: str = "1g") -> None:
        self.memory = memory
        self.label = f"{LABEL}={uuid.uuid4().hex[:12]}"
        self.starting: set[asyncio.Task[str]] = set()

    async def start(self, image: str) -> DockerRoom:
        words = ["run", "--detach", "--label", self.label, "--network", "none", "--memory", self.memory]
        for folder in MEMORY_FOLDERS:
            words += ["--tmpfs", folder]
        # Shielded, so that a cancelled start cannot leave behind a container that `close` never saw.
        task = asyncio.ensure_future(must(*words, image, timeout=120))
        self.starting.add(task)
        task.add_done_callback(self.starting.discard)
        return DockerRoom(self, await asyncio.shield(task))

    async def open(self, moment: Moment, *, keep: Keep = "whole") -> NoReturn:
        raise EngineError(NO_MEMORY)

    async def drop(self, moment: Moment) -> None: ...

    async def close(self) -> None:
        await asyncio.gather(*self.starting, return_exceptions=True)
        found = await must("ps", "--all", "--quiet", "--filter", f"label={self.label}")
        if found:
            await must("rm", "--force", "--volumes", *found.split(), timeout=120)
