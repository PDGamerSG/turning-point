"""From collected practice to training sets that differ only in the lesson, and to the truth of the labels.

    python -m turning_point.prepare runs/practice-* --out runs/train

`whole` and `files` get the same conversations, in the same number. Only the action to learn can differ: the
one that worked in whole copies, or the one that worked in files-only copies. `outcome` gets steps of attempts
that passed, as many per kind of problem as the other two where it has them.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

from . import problems
from .agent import parse
from .dataset import (
    Choice,
    Count,
    Example,
    distinct,
    example,
    from_attempts,
    read_jsonl,
    verified,
    write_jsonl,
)

MAX_CHARACTERS = 14_000
"""Longer conversations would not fit the trainer. They are left out here, for every arm alike."""

Kind = tuple[str, str]
"""A family, and whether the work was alive when the problem began."""


def kind(family: str, seed: int) -> Kind:
    return family, problems.solution_kind(problems.make(family, seed))


@dataclass(frozen=True)
class Lesson:
    """One moment, and what each kind of copy says is the right next action."""

    whole: Example
    files: Example
    contrast: float
    """How much the choice mattered: the largest gap between two actions, in either kind of copy."""

    @property
    def differs(self) -> bool:
        return decision(self.whole.action) != decision(self.files.action)


def decision(action: str) -> tuple[str, str]:
    act = parse(action)
    return act.kind, act.command


def by_moment(choices: Iterable[Choice]) -> list[dict[str, Choice]]:
    moments: dict[tuple, dict[str, Choice]] = defaultdict(dict)
    for one in choices:
        arms = moments[one.family, one.seed, one.step]
        if one.arm in arms:
            raise ValueError(f"collected twice: {one.family}-{one.seed} step {one.step} ({one.arm})")
        arms[one.arm] = one
    return [arms for _, arms in sorted(moments.items()) if {"whole", "files"} <= arms.keys()]


def lesson(whole: Choice, files: Choice) -> Lesson | None:
    """None when either kind of copy cannot name an action that works."""
    good, other = verified(whole), verified(files)
    if not good or not other:
        return None
    # Equally good actions are no disagreement: if one is right in both, both teach that one.
    shared = {decision(one.action) for one in other}
    both = next((one for one in good if decision(one.action) in shared), None)
    if both:
        same = next(one for one in other if decision(one.action) == decision(both.action))
        good, other = [both], [same]
    return Lesson(example(whole, good[0]), example(files, other[0]), max(_gap(whole), _gap(files)))


def _gap(choice: Choice) -> float:
    rates = [one.fresh.rate for one in choice.tried if one.fresh.copies]
    return max(rates) - min(rates) if rates else 0.0


def lessons(moments: Iterable[dict[str, Choice]], per_attempt: int = 3) -> list[Lesson]:
    """At most a few moments of each attempt, those where the choice mattered most, earlier ones first."""
    attempts: dict[tuple[str, int], list[Lesson]] = defaultdict(list)
    for arms in moments:
        found = lesson(arms["whole"], arms["files"])
        if found and _fits(found.whole) and _fits(found.files):
            attempts[found.whole.family, found.whole.seed].append(found)
    picked = []
    for found in attempts.values():
        picked += sorted(found, key=lambda one: (-one.contrast, one.whole.step))[:per_attempt]
    return picked


def _fits(one: Example) -> bool:
    return sum(len(message["content"]) for message in one.messages) + len(one.action) <= MAX_CHARACTERS


def outcome_examples(attempts: Iterable[dict], budget: dict[str, int], per_attempt: int = 3) -> list[Example]:
    """Steps of passed attempts, from no more agent steps than the whole-copy arm spent on that problem."""
    spent: Counter[str] = Counter()
    made: list[Example] = []
    for row in attempts:
        if spent[row["task"]] >= budget.get(row["task"], 0):
            continue
        spent[row["task"]] += row["steps"]
        steps = from_attempts("outcome", row["group"], row["seed"], row["talk"], bool(row["passed"]))
        made += _shuffled(filter(_fits, steps))[:per_attempt]
    return distinct(made)


def _shuffled(items: Iterable[Example]) -> list[Example]:
    """An order that has nothing to do with the content, and is the same every time."""
    return sorted(items, key=lambda one: hashlib.sha256(json.dumps(asdict(one)).encode()).digest())


def like(wanted: Counter[Kind], pool: Iterable[Example]) -> list[Example]:
    """As many of each kind as `wanted` asks for, or all there are."""
    kinds: dict[Kind, list[Example]] = defaultdict(list)
    for one in _shuffled(pool):
        kinds[kind(one.family, one.seed)].append(one)
    return [one for name, count in sorted(wanted.items()) for one in kinds[name][:count]]


@dataclass
class Labels:
    """The same action at the same moment, scored on fresh copies of both kinds."""

    same: int = 0
    reversed: int = 0
    unclear: int = 0
    """Between 1 in 4 and 3 in 4 passes in either kind of copy."""
    files_find_nothing: int = 0
    """Moments where whole copies name an action that works and files-only copies name none."""
    whole_finds_nothing: int = 0


def labels(moments: Iterable[dict[str, Choice]], *, min_copies: int = 4) -> dict[Kind, Labels]:
    out: dict[Kind, Labels] = defaultdict(Labels)
    for arms in moments:
        whole, files = arms["whole"], arms["files"]
        row = out[kind(whole.family, whole.seed)]
        other = {decision(one.action): one.fresh for one in files.tried}
        for one in whole.tried:
            count = other.get(decision(one.action), Count(0, 0))
            if min(one.fresh.copies, count.copies) < min_copies:
                continue
            marks = _mark(one.fresh), _mark(count)
            if None in marks:
                row.unclear += 1
            elif marks[0] == marks[1]:
                row.same += 1
            else:
                row.reversed += 1
        works = bool(verified(whole)), bool(verified(files))
        row.files_find_nothing += works == (True, False)
        row.whole_finds_nothing += works == (False, True)
    return dict(out)


def _mark(count: Count) -> bool | None:
    return True if count.rate >= 0.75 else False if count.rate <= 0.25 else None


def _rows(folders: Sequence[Path], name: str) -> list[dict]:
    paths = [folder / name for folder in folders]
    return [json.loads(line) for path in paths if path.exists() for line in path.read_text().splitlines()]


def prepare(folders: Sequence[Path], per_attempt: int = 3) -> tuple[dict[str, list[Example]], dict]:
    costs = _rows(folders, "costs.jsonl")
    complete = {row["task"] for row in costs}
    paths = [folder / "choices.jsonl" for folder in folders]
    choices = [one for path in paths if path.exists() for one in read_jsonl(path, Choice)]
    choices = [one for one in choices if f"{one.family}-{one.seed}" in complete]

    moments = by_moment(choices)
    taught = lessons(moments, per_attempt)
    wanted = Counter(kind(one.whole.family, one.whole.seed) for one in taught)
    budget = {row["task"]: row["steps"]["whole"] for row in costs}
    pool = outcome_examples(_rows(folders, "attempts.jsonl"), budget, per_attempt)
    sets = {
        "whole": [one.whole for one in taught],
        "files": [one.files for one in taught],
        "outcome": like(wanted, pool),
    }
    steps: Counter[str] = Counter()
    for row in costs:
        steps.update(row["steps"])
    report = {
        "problems": len(costs),
        "problems_without_result": len(_rows(folders, "broken.jsonl")),
        "agent_steps": steps,
        "moments": len(moments),
        "examples": {arm: len(rows) for arm, rows in sets.items()},
        "lessons_that_differ": sum(one.differs for one in taught),
        "outcome_examples_available": len(pool),
        "examples_by_kind": {"/".join(name): count for name, count in sorted(wanted.items())},
        "labels": {"/".join(name): asdict(row) for name, row in sorted(labels(moments).items())},
    }
    return sets, report


def main() -> None:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("folders", nargs="+", type=Path)
    ask.add_argument("--per-attempt", type=int, default=3)
    ask.add_argument("--out", type=Path, default=Path("runs/train"))
    given = ask.parse_args()
    sets, report = prepare(given.folders, given.per_attempt)
    given.out.mkdir(parents=True, exist_ok=True)
    for arm, rows in sets.items():
        write_jsonl(given.out / f"{arm}.jsonl", rows)
    (given.out / "report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
