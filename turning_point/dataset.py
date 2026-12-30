"""Turn measured choices into training data. Only the next action is exported, never what came after."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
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
    """A verified good next action. `behind` is how far its rate was below the best one tried."""

    arm: str
    family: str
    seed: int
    step: int
    messages: list[Message]
    action: str
    first: Count
    fresh: Count
    behind: float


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


def good_actions(
    choices: Iterable[Choice],
    *,
    min_copies: int = 4,
    min_rate: float = 0.5,
    max_behind: float = 0.0,
    per_choice: int = 1,
) -> list[Example]:
    """Next actions that hold up on fresh copies.

    An action need not beat the others. A look at the current state often leads to the same success
    as another look, and the model must learn to look. It must only be good, and not worse than the
    best action tried from the same moment by more than `max_behind`.
    """
    examples = []
    for choice in choices:
        tried = [one for one in _usable(choice) if one.fresh.copies >= min_copies]
        if not tried:
            continue
        best = max(one.fresh.rate for one in tried)
        good = [one for one in tried if one.fresh.rate >= max(min_rate, best - max_behind)]
        good.sort(key=lambda one: (-one.fresh.rate, -one.fresh.copies, one.action))
        examples += [
            Example(
                **_place(choice),
                action=one.action,
                first=one.first,
                fresh=one.fresh,
                behind=best - one.fresh.rate,
            )
            for one in good[:per_choice]
        ]
    return distinct(examples)


def from_attempts(arm: str, family: str, seed: int, talk: list[Message], passed: bool) -> list[Example]:
    """The usual way to learn from outcomes: every action of an attempt that passed counts as good."""
    if not passed:
        return []
    acts = [i for i, message in enumerate(talk) if message["role"] == "assistant"]
    return [
        Example(arm, family, seed, step, talk[:i], talk[i]["content"], Count(1, 1), Count(0, 0), 0.0)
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


def even_arms(arms: Mapping[str, Sequence[Example]], limit: int | None = None) -> dict[str, list[Example]]:
    """Cut every arm to the same number of examples from each family. Nothing is ever repeated.

    A family is used only as far as the poorest arm goes. `limit` caps the total per arm and is
    shared between the families as evenly as they allow.
    """
    if not arms:
        return {}
    pools: dict[str, dict[str, list[Example]]] = {}
    for arm, examples in arms.items():
        pools[arm] = defaultdict(list)
        for example in sorted(distinct(examples), key=_identity):
            pools[arm][example.family].append(example)
    families = sorted(set().union(*pools.values()))
    room = {family: min(len(pool.get(family, ())) for pool in pools.values()) for family in families}
    share: Counter[str] = Counter()
    left = sum(room.values()) if limit is None else min(limit, sum(room.values()))
    while left:
        for family in families:
            if left and share[family] < room[family]:
                share[family] += 1
                left -= 1
    return {
        arm: [example for family in families for example in pool.get(family, [])[: share[family]]]
        for arm, pool in pools.items()
    }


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
