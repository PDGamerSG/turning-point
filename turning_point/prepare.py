"""From collected practice to equal training sets, and to the first result: how true are the labels?

python -m turning_point.prepare runs/collect-* --out runs/train
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from pathlib import Path

from .agent import parse
from .dataset import Choice, Count, Example, even_arms, from_attempts, good_actions, read_jsonl, write_jsonl

ARMS = ("outcome", "files", "whole")


@dataclass
class Agreement:
    """The same action at the same moment, scored in whole and in files-only copies, both on fresh copies."""

    same: int = 0
    reversed: int = 0
    files_silent: int = 0
    """Whole copies found an action that works, files-only copies found none that does."""
    unclear: int = 0


def all_scores(one) -> Count:
    return Count(one.first.passes + one.fresh.passes, one.first.copies + one.fresh.copies)


def agreement(choices: Iterable[Choice], *, min_copies: int = 4) -> dict[str, Agreement]:
    """Per family. A label is "good" from 3 of 4 passes up and "bad" from 1 of 4 down; between is unclear."""
    moments: dict[tuple, dict[str, Choice]] = defaultdict(dict)
    for one in choices:
        moments[one.family, one.seed, one.step][one.arm] = one
    out: dict[str, Agreement] = defaultdict(Agreement)
    for (family, _, _), arms in moments.items():
        if not {"whole", "files"} <= arms.keys():
            continue
        whole, files = (
            {
                (act.kind, act.command): all_scores(one)
                for one in arms[arm].tried
                for act in [parse(one.action)]
            }
            for arm in ("whole", "files")
        )
        row = out[family]
        for key in whole.keys() & files.keys():
            if whole[key].copies < min_copies or files[key].copies < min_copies:
                continue
            marks = {arm: _mark(count) for arm, count in (("whole", whole[key]), ("files", files[key]))}
            if None in marks.values():
                row.unclear += 1
            elif marks["whole"] == marks["files"]:
                row.same += 1
            else:
                row.reversed += 1
        works = [any(_mark(count) for count in table.values() if count.copies) for table in (whole, files)]
        row.files_silent += works == [True, False]
    return dict(out)


def _mark(count: Count) -> bool | None:
    return True if count.rate >= 0.75 else False if count.rate <= 0.25 else None


def examples(folders: Iterable[Path]) -> tuple[dict[str, list[Example]], list[Choice], Counter[str]]:
    """Examples per arm, all choices, and the agent steps each arm spent."""
    choices: list[Choice] = []
    made: dict[str, list[Example]] = {arm: [] for arm in ARMS}
    steps: Counter[str] = Counter()
    for folder in folders:
        if (path := folder / "choices.jsonl").exists():
            choices += read_jsonl(path, Choice)
        for row in _rows(folder / "attempts.jsonl"):
            made["outcome"] += from_attempts("outcome", row["group"], row["seed"], row["talk"], row["passed"])
        for row in _rows(folder / "costs.jsonl"):
            steps.update(row["steps"])
    for arm in ("files", "whole"):
        made[arm] = good_actions(one for one in choices if one.arm == arm)
    return made, choices, steps


def _rows(path: Path) -> Iterable[dict]:
    return map(json.loads, path.read_text().splitlines()) if path.exists() else ()


def main() -> None:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("folders", nargs="+", type=Path)
    ask.add_argument("--limit", type=int, help="examples per arm at most")
    ask.add_argument("--out", type=Path, default=Path("runs/train"))
    given = ask.parse_args()

    made, choices, steps = examples(given.folders)
    even = even_arms(made, given.limit)
    given.out.mkdir(parents=True, exist_ok=True)
    for arm, rows in even.items():
        write_jsonl(given.out / f"{arm}.jsonl", rows)
    labels = agreement(choices)
    report = {
        "steps": steps,
        "examples_found": {arm: len(rows) for arm, rows in made.items()},
        "examples_per_1000_steps": {
            arm: round(1000 * len(rows) / steps[arm], 1) for arm, rows in made.items() if steps[arm]
        },
        "examples_used": {arm: Counter(one.family for one in rows) for arm, rows in even.items()},
        "labels": {family: asdict(row) for family, row in sorted(labels.items())},
    }
    (given.out / "report.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
