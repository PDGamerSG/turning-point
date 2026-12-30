"""A local open model behind llama.cpp's `llama-server`, and a scripted stand-in for tests."""

from __future__ import annotations

import asyncio
import http.client
import json
import shutil
import socket
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import AsyncIterator, Callable, Iterable, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from turning_point.engine import EngineError

Message = dict[str, str]
"""One chat turn: {"role": "system" | "user" | "assistant", "content": "..."}."""


@dataclass(frozen=True)
class Reply:
    """What the model wrote. `cut` means it hit the token limit before it finished."""

    text: str
    cut: bool = False
    prompt_tokens: int = 0
    cached_tokens: int = 0
    tokens: int = 0
    seconds: float = 0.0


class Model(Protocol):
    async def reply(
        self, messages: Sequence[Message], *, seed: int, temperature: float, max_tokens: int = 256
    ) -> Reply: ...


class LlamaModel:
    """Client for a running `llama-server`. Safe to call many times at once."""

    def __init__(self, url: str, *, timeout: float = 300) -> None:
        self.url, self.timeout = url.rstrip("/"), timeout

    async def reply(
        self, messages: Sequence[Message], *, seed: int, temperature: float, max_tokens: int = 256
    ) -> Reply:
        body = {
            "messages": list(messages),
            "seed": seed,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "cache_prompt": True,
            # Hybrid models think at length by default; an agent step must stay short.
            "chat_template_kwargs": {"enable_thinking": False},
        }
        began = time.monotonic()
        answer = await asyncio.to_thread(self._post, "/v1/chat/completions", body)
        try:
            choice, usage = answer["choices"][0], answer.get("usage", {})
            return Reply(
                text=choice["message"].get("content") or "",
                cut=choice.get("finish_reason") == "length",
                prompt_tokens=usage.get("prompt_tokens", 0),
                cached_tokens=(usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0),
                tokens=usage.get("completion_tokens", 0),
                seconds=time.monotonic() - began,
            )
        except (KeyError, IndexError, TypeError, AttributeError) as error:
            raise EngineError(f"model server: unexpected answer {str(answer)[:300]}") from error

    def _post(self, path: str, body: dict) -> dict:
        request = urllib.request.Request(
            self.url + path, json.dumps(body).encode(), {"Content-Type": "application/json"}
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            detail = error.read()[:300].decode(errors="replace")
            raise EngineError(f"model server: HTTP {error.code} {detail}") from error
        except (OSError, http.client.HTTPException, ValueError) as error:
            raise EngineError(f"model server: {error!r}") from error


@asynccontextmanager
async def serve(
    gguf: str | Path,
    *,
    adapter: str | Path | None = None,
    parallel: int = 4,
    context: int = 16384,
    threads: int | None = None,
    gpu: bool = True,
    ready_within: float = 180,
) -> AsyncIterator[LlamaModel]:
    """Run `llama-server` for the length of a `with` block.

    `context` is the limit of one conversation. `parallel` requests are answered at the same time.
    """
    program = shutil.which("llama-server")
    if not program:
        raise EngineError("llama-server is not installed (see scripts/get-model.sh)")
    for file in filter(None, (gguf, adapter)):
        if not Path(file).is_file():
            raise EngineError(f"no such model file: {file}")

    port = _free_port()
    command = [program, "--model", str(gguf), "--host", "127.0.0.1", "--port", str(port), "--no-webui"]
    command += ["--parallel", str(parallel), "--ctx-size", str(context * parallel)]
    if adapter:
        command += ["--lora", str(adapter)]
    if threads:
        command += ["--threads", str(threads)]
    if not gpu:
        command += ["--device", "none", "--gpu-layers", "0"]

    with tempfile.TemporaryFile() as log:
        process = await asyncio.create_subprocess_exec(*command, stdout=log, stderr=log)
        try:
            await _until_ready(f"http://127.0.0.1:{port}", process, log, ready_within)
            yield LlamaModel(f"http://127.0.0.1:{port}")
        finally:
            if process.returncode is None:
                process.terminate()
                try:
                    await asyncio.wait_for(process.wait(), 10)
                except TimeoutError:
                    process.kill()
                    await process.wait()


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


async def _until_ready(url: str, process: asyncio.subprocess.Process, log, seconds: float) -> None:
    def healthy() -> bool:
        try:
            with urllib.request.urlopen(f"{url}/health", timeout=2) as response:
                return response.status == 200
        except (OSError, http.client.HTTPException):
            return False

    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline and process.returncode is None:
        if await asyncio.to_thread(healthy):
            return
        await asyncio.sleep(0.2)
    log.seek(0)
    tail = log.read()[-1500:].decode(errors="replace")
    raise EngineError(f"llama-server did not start (exit code {process.returncode}):\n{tail}")


class ScriptedModel:
    """Gives prepared answers in order, or computes them from the conversation and the seed."""

    def __init__(self, answers: Iterable[str] | Callable[[Sequence[Message], int], str]) -> None:
        self._answers = answers if callable(answers) else iter(answers)
        self.calls: list[list[Message]] = []

    async def reply(
        self, messages: Sequence[Message], *, seed: int, temperature: float, max_tokens: int = 256
    ) -> Reply:
        self.calls.append([dict(message) for message in messages])
        if callable(self._answers):
            return Reply(self._answers(messages, seed))
        try:
            return Reply(next(self._answers))
        except StopIteration:
            raise EngineError("the scripted model has no more answers") from None
