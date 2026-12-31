"""Read the follow-up of docs/tell-more.md: python scripts/told.py [FOLDER...]

The folders hold the answers.jsonl files of the four new arms, as the run gives them. Without a folder the
published ones in results/exam are read, as are the arms they are compared with. Written before the new arms' answers were opened. Prints markdown, and shows no score unless
every new arm sat exactly the exam's problems.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from turning_point.exam import Answer, compare
from turning_point.report import conduct, load, parts
from turning_point.stats import wilson

ROOT = Path(__file__).parent.parent
NEW = ("base-told-steps", "base-told-twice", "base-told-example", "files-told")
OLD = ("base", "base-told", "files", "whole")
ARMS = (*OLD[:3], *NEW, OLD[3])
EXPECTED = (
    "`steps` and `twice` pass fewer than 80.",
    "`example` passes most of the three, but fewer than the student taught by whole copies (152).",
    "`files-told` passes more than the 102 without the sentence, and fewer than 152.",
    "If one of them reaches 152, one sentence does as much as our training, and we say so on the first page.",
)
"""The sentences under "We expect", word for word."""


def missing(rows: Sequence[Answer], tasks: set[str]) -> list[str]:
    """Why these rows are not one full sitting of the exam by each new arm. Empty if they are."""
    out = []
    for arm in NEW:
        mine = [one for one in rows if one.arm == arm]
        seen = Counter(one.task for one in mine)
        for what, names in (
            ("not sat", tasks - set(seen)),
            ("sat without a result", {one.task for one in mine if one.passed is None}),
            ("sat more than once", {task for task, times in seen.items() if times > 1}),
            ("not in the exam", set(seen) - tasks),
        ):
            if names:
                out.append(f"`{arm}`: {len(names)} problems {what}: {', '.join(sorted(names))}")
    return out


def passed(rows: Sequence[Answer], arm: str) -> int:
    return sum(bool(one.passed) for one in rows if one.arm == arm)


def p_value(chance: float) -> str:
    return "p < 0.001" if chance < 0.001 else f"p = {chance:.3f}"


def table(head: Sequence[str], lines: Sequence[Sequence[object]]) -> list[str]:
    rows = [head, ["---"] * len(head), *lines]
    return ["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows]


def verdict(rows: Sequence[Answer]) -> tuple[list[str], str]:
    """What is said first, and the one comparison of the plan."""
    total = len({one.task for one in rows})
    score = {arm: passed(rows, arm) for arm in ARMS}
    top = max(score[arm] for arm in NEW)
    tied = [arm for arm in NEW if score[arm] == top]
    # Among equals, take the one that tells least in favour of our training.
    best = max((compare(rows, "whole", arm) for arm in tied), key=lambda one: one.chance)
    arm, whole, clear = best.second, score["whole"], best.chance < 0.05
    how = {
        "files-told": "an instruction to the student that had been taught by disk copies",
    }.get(arm, "an instruction to the untrained student")
    named = f"`{arm}` ({how}) passed {top} of {total}, whole copies {whole}"
    if top > whole and clear:
        first = f"**An instruction did better than the training:** {named}."
    elif top >= whole:
        first = f"**An instruction did as well as the training:** {named}."
    elif not clear:
        first = (
            f"**We cannot say that the training did better than the best instruction:** {named}, "
            "and the test does not tell them apart."
        )
    else:
        first = f"**The training passed more than each of the four instructions.** The best one, {named}."
    comparison = (
        f"`whole` against `{arm}`: only `whole` passed {best.only_first}, only `{arm}` passed "
        f"{best.only_second}; difference {best.gain:+.1%} (95% range {best.low:+.1%} to {best.high:+.1%}); "
        f"exact McNemar, two-sided, {p_value(best.chance)}."
    )
    if len(tied) > 1:
        names = ", ".join(f"`{one}`" for one in tied)
        comparison += f" {names} passed equally many; the one with the largest p is shown."
    comparison += " The best of four was picked afterwards, which counts against `whole`."
    return [first], comparison


def expectations(rows: Sequence[Answer]) -> list[str]:
    score = {arm: passed(rows, arm) for arm in ARMS}
    steps, twice, example, files_told = (score[arm] for arm in NEW)
    files, whole = score["files"], score["whole"]
    reached = [f"`{arm}` ({score[arm]})" for arm in NEW if score[arm] >= whole]
    held = (
        (steps < 80 and twice < 80, f"`steps` {steps}, `twice` {twice}"),
        (
            max(steps, twice) < example < whole,
            f"`example` {example}; `steps` {steps}, `twice` {twice}; whole copies {whole}",
        ),
        (files < files_told < whole, f"`files-told` {files_told}; `files` {files}; whole copies {whole}"),
    )
    out = [
        f'- "{said}" **{"Held" if true else "Did not hold"}**: {numbers}.'
        for said, (true, numbers) in zip(EXPECTED, held, strict=False)
    ]
    if reached:
        then = f"**It happened**: {', '.join(reached)} reached {whole}. It must be said on the first page."
        if score["files-told"] >= whole:
            then += (
                " `files-told` is not an instruction alone: that student had also learned from disk copies."
            )
    else:
        then = f"**It did not happen**: none of the four reached {whole}."
    return [*out, f'- "{EXPECTED[3]}" {then}']


def markdown(rows: Sequence[Answer]) -> str:
    total = len({one.task for one in rows})
    first, comparison = verdict(rows)
    ranges = []
    for arm in ARMS:
        low, high = wilson(passed(rows, arm), total)
        ranges.append([f"`{arm}`", f"{passed(rows, arm)} of {total}", f"{low:.0%} to {high:.0%}"])
    split = parts(rows)
    kinds = sorted({one.task.rpartition("-")[0] for one in rows})

    def by(title: str, names: Sequence[str]) -> list[str]:
        lines = []
        for name in names:
            some = split.get(name, [])
            of = len({one.task for one in some})
            lines.append([name, *(f"{passed(some, arm)}/{of}" for arm in ARMS)])
        return [f"## {title}", "", *table(["passed", *(f"`{arm}`" for arm in ARMS)], lines), ""]

    went = conduct(rows)
    moves = [
        [
            f"`{arm}`",
            f"{went[arm].moved} of {went[arm].problems}",
            f"{went[arm].redid_live_work} of {went[arm].live}",
        ]
        for arm in ARMS
    ]
    out = [
        *first,
        "",
        "## Passed",
        "",
        *table(["arm", "passed", "95% range"], ranges),
        "",
        "## The one comparison of the plan",
        "",
        comparison,
        "",
        *by("By kind", kinds),
        *by(
            "Live and dead work", [name for name in ("work live", "work dead", "work none") if name in split]
        ),
        *by("Practised and new kinds", ["practised kinds", "kinds never practised"]),
        "## First moves",
        "",
        "Only problems that have a live and a dead version.",
        "",
        *table(["arm", "gave a first move", "did live work again"], moves),
        "",
        "## What we expected",
        "",
        *expectations(rows),
    ]
    return "\n".join(out)


def load_exam() -> list[Answer]:
    files = [ROOT / f"results/exam/{arm}.jsonl" for arm in OLD]
    return [Answer(**json.loads(line)) for file in files for line in file.read_text().splitlines()]


def main() -> None:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("folders", nargs="*", type=Path)
    given = ask.parse_args()
    old = load_exam()
    tasks = {one.task for one in old if one.arm == "whole"}
    if given.folders:
        rows = load(given.folders)
    else:
        files = [ROOT / f"results/exam/{arm}.jsonl" for arm in NEW]
        rows = [Answer(**json.loads(line)) for file in files for line in file.read_text().splitlines()]
    new = [one for one in rows if one.arm in NEW]
    if wrong := missing(new, tasks):
        print("No score is shown: the four new arms did not each sit the exam's problems once.\n")
        print("\n".join(f"- {line}" for line in wrong))
        sys.exit(1)
    print(markdown([*old, *new]))


if __name__ == "__main__":
    main()
