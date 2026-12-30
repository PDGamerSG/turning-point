"""Turn measured choices into training data. Only the next action is exported, never what came after."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from pathlib import Path

from turning_point.agent import parse
from turning_point.model import Message


@dataclass(frozen=True)
class Count:
    """How often the problem was solved after an action, over so many copies."""

    passes: int
    copies: int

    def __post_init__(self) -> None:
        if not 0 <= self.passes <= self.copies:
            raise ValueError(f"impossible count: {self.passes} of {self.copies}")

    @property
    def rate(self) -> float:
        return self.passes / self.copies if self.copies else 0.0


@dataclass(frozen=True)
class Tried:
    """One next action. `fresh` counts only copies that were not used to pick this action."""

    action: str
    first: Count
    fresh: Count


@dataclass(frozen=True)
class Choice:
    """One moment of an attempt: the conversation so far and the next actions tried from it."""

    arm: str
    family: str
    seed: int
    step: int
    messages: list[Message]
    tried: list[Tried]


@dataclass(frozen=True)
class Example:
    """A next action worth learning, with the counts that say so."""

    arm: str
    family: str
    seed: int
    step: int
    messages: list[Message]
    action: str
    first: Count
    fresh: Count


@dataclass(frozen=True)
class Pair:
    """Two next actions from the same moment, with a clear difference. Published as data."""

    arm: str
    family: str
    seed: int
    step: int
    messages: list[Message]
    chosen: str
    rejected: str
    chosen_first: Count
    chosen_fresh: Count
    rejected_first: Count
    rejected_fresh: Count


def verified(choice: Choice, *, min_copies: int = 4, min_rate: float = 0.75) -> list[Tried]:
    """The best next actions of a moment, judged on fresh copies only. Several when they are equally good.

    The action the model proposes most often comes first: it is the easiest one to teach.
    """
    good = [one for one in _usable(choice) if one.fresh.copies >= min_copies and one.fresh.rate >= min_rate]
    best = max((one.fresh.rate for one in good), default=0.0)
    return sorted(
        (one for one in good if one.fresh.rate == best), key=lambda one: (-one.first.copies, one.action)
    )


def example(choice: Choice, one: Tried) -> Example:
    return Example(**_place(choice), action=one.action, first=one.first, fresh=one.fresh)


def from_attempts(arm: str, family: str, seed: int, talk: list[Message], passed: bool) -> list[Example]:
    """The usual way to learn from outcomes: every action of an attempt that passed counts as good."""
    if not passed:
        return []
    acts = [i for i, message in enumerate(talk) if message["role"] == "assistant"]
    return [
        Example(arm, family, seed, step, talk[:i], talk[i]["content"], Count(1, 1), Count(0, 0))
        for step, i in enumerate(acts)
        if parse(talk[i]["content"]).kind != "invalid"
    ]


def pairs(choices: Iterable[Choice], *, min_copies: int = 4, min_gap: float = 0.5) -> list[Pair]:
    """Every two actions from one moment whose success on fresh copies differs by `min_gap` or more."""
    found = []
    for choice in choices:
        tried = [one for one in _usable(choice) if one.fresh.copies >= min_copies]
        found += [
            Pair(
                **_place(choice),
                chosen=good.action,
                rejected=bad.action,
                chosen_first=good.first,
                chosen_fresh=good.fresh,
                rejected_first=bad.first,
                rejected_fresh=bad.fresh,
            )
            for good in tried
            for bad in tried
            if good.fresh.rate - bad.fresh.rate >= min_gap
        ]
    return distinct(found)


def _usable(choice: Choice) -> list[Tried]:
    return [one for one in choice.tried if parse(one.action).kind != "invalid"]


def _place(choice: Choice) -> dict:
    return {name: getattr(choice, name) for name in ("arm", "family", "seed", "step", "messages")}


def distinct[T: (Example, Pair)](items: Iterable[T]) -> list[T]:
    """Drop repeats of the same conversation and command, whatever order they come in.

    The copy with the most fresh measurements stays.
    """
    best: dict[str, T] = {}
    for item in sorted(items, key=lambda one: (-_measured(one), _dumps(asdict(one)))):
        best.setdefault(_identity(item), item)
    return sorted(best.values(), key=lambda one: (one.family, one.seed, one.step, _identity(one)))


def _measured(item: Example | Pair) -> int:
    if isinstance(item, Pair):
        return item.chosen_fresh.copies + item.rejected_fresh.copies
    return item.fresh.copies


def _identity(item: Example | Pair) -> str:
    """Two answers with the same command are the same action, however the model explained them."""
    actions = [item.chosen, item.rejected] if isinstance(item, Pair) else [item.action]
    decisions = [(action.kind, action.command) for action in map(parse, actions)]
    return hashlib.sha256(_dumps([item.messages, decisions]).encode()).hexdigest()


def _dumps(data: object) -> str:
    return json.dumps(data, sort_keys=True, ensure_ascii=False)


def write_jsonl(path: str | Path, items: Iterable[Choice | Example | Pair]) -> None:
    with open(path, "w", encoding="utf-8") as file:
        file.writelines(_dumps(asdict(item)) + "\n" for item in items)


def read_jsonl[T: (Choice, Example, Pair)](path: str | Path, kind: type[T]) -> list[T]:
    with open(path, encoding="utf-8") as file:
        return [_load(json.loads(line), kind) for line in file if line.strip()]


def _load[T: (Choice, Example, Pair)](row: dict, kind: type[T]) -> T:
    if kind is Choice:
        row["tried"] = [
            Tried(one["action"], Count(**one["first"]), Count(**one["fresh"])) for one in row["tried"]
        ]
    else:
        for name in row:
            if name.endswith(("first", "fresh")):
                row[name] = Count(**row[name])
    return kind(**row)
