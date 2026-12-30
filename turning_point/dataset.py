"""Examples for training, as lines of JSON."""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from pathlib import Path

from .model import Message


@dataclass(frozen=True)
class Example:
    """A conversation so far, and the next step to learn."""

    arm: str
    family: str
    seed: int
    step: int
    messages: list[Message]
    action: str


def write_jsonl(path: str | Path, examples: Iterable[Example]) -> None:
    lines = [json.dumps(asdict(one), sort_keys=True, ensure_ascii=False) + "\n" for one in examples]
    Path(path).write_text("".join(lines), encoding="utf-8")


def read_jsonl(path: str | Path) -> list[Example]:
    # Not splitlines(): that would also cut at line separators inside a text.
    lines = Path(path).read_text(encoding="utf-8").split("\n")
    return [Example(**json.loads(line)) for line in lines if line]
