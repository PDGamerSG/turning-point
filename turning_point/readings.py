"""Second readings of the exam, beside the frozen report and never in its place.

    python -m turning_point.readings runs/exam-* --out results/exam-readings.json

First a check that the frozen report does not make: exactly the 168 planned problems, sat once by each of the
three arms. Then what docs/exam-addendum.md promised before any score was opened: sittings without a result
for each arm, the main question with those counted as fails and without `held_lock`, the gap for each kind,
and whether live work was done again at any time, not only by the first move.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import asdict, replace
from pathlib import Path

from . import problems
from .exam import Answer, checked, compare
from .report import commands, load

ARMS = ("base", "files", "whole")
PLANNED = {f"{family}-{seed}" for family in problems.FAMILIES for seed in range(10000, 10024)}
REFERENCE = {
    "always continue": 108,
    "always do it again": 60,
    "best fixed list of commands, on paper": 132,
    "do it again only if refused": 144,
    "the same, with the fixed list for held_lock, partly on paper": 156,
}


def planned(answers: Iterable[Answer]) -> list[Answer]:
    """The exam as planned, whole and nothing else, or a ValueError that says what is wrong."""
    rows = checked(answers)
    sat: dict[str, set[str]] = defaultdict(set)
    for one in rows:
        sat[one.arm].add(one.task)
        if one.group != one.task.rpartition("-")[0]:
            raise ValueError(f"{one.task} is filed under {one.group}")
    if set(sat) != set(ARMS):
        raise ValueError(f"the arms are {sorted(sat)}, planned were {list(ARMS)}")
    for arm, tasks in sorted(sat.items()):
        if tasks != PLANNED:
            lacks, more = sorted(PLANNED - tasks), sorted(tasks - PLANNED)
            raise ValueError(f"{arm}: {len(lacks)} missing {lacks[:3]}, {len(more)} not planned {more[:3]}")
    return rows


def ever_redid(one: Answer) -> bool:
    """Was live work done again by any command, also after it had been continued?"""
    family, _, seed = one.task.rpartition("-")
    problem, given = problems.make(family, int(seed)), commands(one.talk)
    return any(problems.first_move(problem, given[at:]) == "redo" for at in range(len(given)))


def readings(answers: Sequence[Answer]) -> dict:
    rows = planned(answers)
    as_fails = [one if one.passed is not None else replace(one, passed=False) for one in rows]
    kinds = list(problems.FAMILIES)
    live = {
        name
        for name in PLANNED
        if problems.solution_kind(problems.make(name.rpartition("-")[0], int(name.rpartition("-")[2])))
        == "live"
    }

    def main(some: list[Answer]) -> dict:
        return asdict(compare(some, "whole", "files"))

    gaps = {}
    for kind in kinds:
        passed = Counter(one.arm for one in rows if one.group == kind and one.passed)
        gaps[kind] = {arm: passed[arm] for arm in ARMS} | {"gap": passed["whole"] - passed["files"]}
    acted = [one for one in rows if one.task in live and one.passed is not None]
    return {
        "no_result": {arm: sum(one.arm == arm and one.passed is None for one in rows) for arm in ARMS},
        "main_no_result_as_fail": main(as_fails),
        "main_without_held_lock": main([one for one in rows if one.group != "held_lock"]),
        "by_kind": gaps,
        "kinds_ahead": {
            "whole": sum(one["gap"] > 0 for one in gaps.values()),
            "files": sum(one["gap"] < 0 for one in gaps.values()),
        },
        "ever_redid_live_work": {
            arm: {
                "problems": sum(one.arm == arm for one in acted),
                "redid": sum(one.arm == arm and ever_redid(one) for one in acted),
            }
            for arm in ARMS
        },
        "reference": REFERENCE,
    }


def main() -> None:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("folders", nargs="+", type=Path)
    ask.add_argument("--out", type=Path, default=Path("runs/exam-readings.json"))
    given = ask.parse_args()
    made = readings(load(given.folders))
    given.out.parent.mkdir(parents=True, exist_ok=True)
    given.out.write_text(json.dumps(made, indent=2) + "\n")
    print(json.dumps(made, indent=2))


if __name__ == "__main__":
    main()
