"""Put an exam together: scores, the paired comparison, and whether each version looked before it acted.

python -m turning_point.report runs/exam-* --out results/exam.json
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path

from . import problems
from .agent import parse
from .exam import Answer, checked, compare, scores

PRACTISED = ("export_job", "unsent_buffer", "held_lock", "wrong_config")
RIGHT = {"live": "continue", "dead": "redo"}


@dataclass
class Conduct:
    """How one arm went about problems that have a live and a dead version."""

    problems: int = 0
    looked_first: int = 0
    """Asked whether the work was alive before the first move."""
    moved: int = 0
    first_move_right: int = 0
    redid_live_work: int = 0
    """The costly mistake: the work was alive, and the first move did it again."""
    live: int = 0


def commands(talk: Iterable[dict]) -> list[str]:
    acts = [parse(one["content"]) for one in talk if one["role"] == "assistant"]
    return [act.command for act in acts if act.kind == "run"]


def conduct(answers: Iterable[Answer]) -> dict[str, Conduct]:
    out: dict[str, Conduct] = defaultdict(Conduct)
    for one in answers:
        family, _, seed = one.task.rpartition("-")
        problem = problems.make(family, int(seed))
        kind = problems.solution_kind(problem)
        if one.passed is None or kind not in RIGHT:
            continue
        given, row = commands(one.talk), out[one.arm]
        move = problems.first_move(problem, given)
        row.problems += 1
        row.live += kind == "live"
        row.looked_first += problems.looked_first(problem, given)
        row.moved += move is not None
        row.first_move_right += move == RIGHT[kind]
        row.redid_live_work += kind == "live" and move == "redo"
    return dict(out)


def parts(answers: Iterable[Answer]) -> dict[str, list[Answer]]:
    """The parts that docs/exam-plan.md names, and every kind of problem by itself."""
    out: dict[str, list[Answer]] = defaultdict(list)
    for one in answers:
        family, _, seed = one.task.rpartition("-")
        out[f"work {problems.solution_kind(problems.make(family, int(seed)))}"].append(one)
        out["practised kinds" if family in PRACTISED else "kinds never practised"].append(one)
        out[family].append(one)
    return dict(out)


def _pairs(arms: Sequence[str]) -> list[tuple[str, str]]:
    wanted = [("whole", "files"), *((arm, "base") for arm in arms if arm != "base")]
    return [(a, b) for a, b in wanted if a in arms and b in arms]


def report(answers: Sequence[Answer]) -> dict:
    rows = checked(answers)
    arms = sorted({one.arm for one in rows})
    return {
        "problems": len({one.task for one in rows}),
        "no_result": sum(one.passed is None for one in rows),
        "scores": [asdict(one) for one in scores(rows)],
        "comparisons": [asdict(compare(rows, a, b)) for a, b in _pairs(arms)],
        "parts": {
            name: {
                "scores": {one.arm: [one.passes, one.runs] for one in scores(some) if one.group == "all"},
                "comparisons": [asdict(compare(some, a, b)) for a, b in _pairs(arms)],
            }
            for name, some in sorted(parts(rows).items())
        },
        "conduct": {arm: asdict(row) for arm, row in sorted(conduct(rows).items())},
    }


def load(folders: Iterable[Path]) -> list[Answer]:
    files = [file for folder in folders for file in sorted(folder.rglob("answers.jsonl"))]
    return [Answer(**json.loads(line)) for file in files for line in file.read_text().splitlines()]


def main() -> None:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("folders", nargs="+", type=Path)
    ask.add_argument("--out", type=Path, default=Path("runs/exam.json"))
    given = ask.parse_args()
    made = report(load(given.folders))
    given.out.parent.mkdir(parents=True, exist_ok=True)
    given.out.write_text(json.dumps(made, indent=2) + "\n")
    for one in made["scores"]:
        share = f"{one['passes']}/{one['runs']}"
        print(f"{one['arm']:9}{one['group']:15}{share:9}{one['low']:.0%} to {one['high']:.0%}")
    for one in made["comparisons"]:
        print(
            f"{one['first']} against {one['second']}: {one['gain']:+.1%} "
            f"({one['low']:+.1%} to {one['high']:+.1%}), p = {one['chance']:.3f}, {one['problems']} problems"
        )
    for name, some in made["parts"].items():
        shares = ", ".join(f"{arm} {passes}/{runs}" for arm, (passes, runs) in some["scores"].items())
        gaps = [f"{one['first']}-{one['second']} {one['gain']:+.0%}" for one in some["comparisons"]]
        print(f"  {name:22}{shares}   {', '.join(gaps)}")
    for arm, row in made["conduct"].items():
        print(arm, row)


if __name__ == "__main__":
    main()
