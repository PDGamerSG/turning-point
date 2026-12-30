"""From solved incidents and the student's attempts to two training sets that differ only in the lesson.

    python -m turning_point.prepare runs/solve-*/tables-* --out runs/train

`whole` and `files` get the same conversations, in the same number. Only the step to learn can differ: the
best command according to the table, or the best one according to files-only copies of the same position.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import asdict
from functools import cache, partial
from pathlib import Path

from . import problems, tasks
from .dataset import Example, write_jsonl
from .jobs import EXAM_SEEDS
from .solve import Table, findings
from .teach import STOP, Lesson, Turn, lesson, tally

MAX_CHARACTERS = 14_000
"""Longer conversations would not fit the trainer. They are left out for both arms alike."""


def load(folders: Iterable[Path]) -> tuple[dict[str, Table], list[tuple[str, int, int, Turn]]]:
    """Tables by problem, and (family, seed, attempt, turn) for every step the student took."""
    tables: dict[str, Table] = {}
    turns = []
    for folder in folders:
        for path in sorted(folder.glob("*.json")):
            table = Table.from_dict(json.loads(path.read_text()))
            if table.name in tables:
                raise ValueError(f"solved twice: {table.name}")
            tables[table.name] = table
        notes = folder / "turns.jsonl"
        for line in notes.read_text(encoding="utf-8").split("\n") if notes.exists() else ():
            if line:
                row = json.loads(line)
                turn = Turn(**{name: row[name] for name in Turn.__dataclass_fields__})
                turns.append((row["family"], row["seed"], row["attempt"], turn))
    return tables, turns


@cache
def _problem(family: str, seed: int) -> problems.Problem:
    return problems.make(family, seed)


def look_up(family: str, seed: int, table: Table, turn: Turn) -> Lesson | None:
    problem = _problem(family, seed)
    seen = "\n".join(message["content"] for message in turn.messages)
    return lesson(
        table.name,
        table,
        turn,
        tasks.next_look(problem, turn.commands),
        lambda turn, move: tasks.may_know(problem, turn.commands, seen, move),
    )


def part(problem: problems.Problem, one: Lesson) -> str:
    """What a lesson is about: where the arms part, a look, an act, or knowing when to stop."""
    if one.whole != one.files:
        return "differ"
    if one.whole == STOP:
        return "stop"
    looks = {*problems.fix(problem), *problems.files_fix(problem)} - set(problems.moves(problem))
    return "look" if one.whole in looks else "act"


LIMITS = {"differ": 2, "act": 2, "look": 1, "stop": 1}
"""Lessons kept of one attempt. Looking and stopping are the same in both arms and must not drown the rest."""


def choose(found: Sequence[tuple[str, int, int, Lesson]]) -> list[tuple[str, int, str, Lesson]]:
    """A few lessons of every attempt, each conversation once."""
    taken: Counter[tuple] = Counter()
    seen: set[str] = set()
    chosen = []
    for family, seed, attempt, one in found:
        if one.whole is None or one.files is None:
            continue
        if sum(len(message["content"]) for message in one.messages) > MAX_CHARACTERS:
            continue
        talk, about = json.dumps(one.messages), part(_problem(family, seed), one)
        if talk in seen or taken[family, seed, attempt, about] >= LIMITS[about]:
            continue
        seen.add(talk)
        taken[family, seed, attempt, about] += 1
        chosen.append((family, seed, about, one))
    return chosen


def action(step: str) -> str:
    return step if step == STOP else f"```bash\n{step}\n```"


def prepare(folders: Iterable[Path]) -> tuple[dict[str, list[Example]], dict]:
    tables, turns = load(folders)
    if late := [name for name in tables if int(name.rpartition("-")[2]) >= EXAM_SEEDS]:
        raise ValueError(f"exam problems must not be practised: {late[:3]}")
    looked = [
        (family, seed, attempt, table, turn, look_up(family, seed, table, turn))
        for family, seed, attempt, turn in turns
        if (table := tables.get(f"{family}-{seed}"))
    ]
    chosen = choose([(f, s, a, one) for f, s, a, _, _, one in looked if one])
    make = partial(_example, chosen)
    sets = {"whole": make("whole"), "files": make("files")}
    kinds: dict[str, Counter[str]] = defaultdict(Counter)
    for family, seed, about, _ in chosen:
        kinds[f"{family}/{problems.solution_kind(_problem(family, seed))}"][about] += 1
    report = {
        "problems": len(tables),
        "positions": asdict(findings(tables.values())),
        "machines": sum(table.machines for table in tables.values()),
        "merges_audited": sum(table.audit.get("merges_checked", 0) for table in tables.values()),
        "moves_compared": sum(table.audit.get("moves_compared", 0) for table in tables.values()),
        "moves_different": sum(table.audit.get("different", 0) for table in tables.values()),
        "moves_from_lost": sum(table.audit.get("moves_from_lost", 0) for table in tables.values()),
        "lost_but_repaired": sum(table.audit.get("repaired", 0) for table in tables.values()),
        "attempts": len({(family, seed, attempt) for family, seed, attempt, *_ in looked}),
        "turns": asdict(tally((table, turn, one) for *_, table, turn, one in looked)),
        "examples": {arm: len(rows) for arm, rows in sets.items()},
        "examples_by_kind": {name: dict(count) for name, count in sorted(kinds.items())},
    }
    return sets, report


def _example(chosen: list[tuple[str, int, str, Lesson]], arm: str) -> list[Example]:
    return [
        Example(arm, family, seed, one.step, one.messages, action(getattr(one, arm)))
        for family, seed, _, one in chosen
    ]


def main() -> None:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("folders", nargs="+", type=Path)
    ask.add_argument("--out", type=Path, default=Path("runs/train"))
    given = ask.parse_args()
    sets, report = prepare(given.folders)
    given.out.mkdir(parents=True, exist_ok=True)
    for arm, rows in sets.items():
        write_jsonl(given.out / f"{arm}.jsonl", rows)
    (given.out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
