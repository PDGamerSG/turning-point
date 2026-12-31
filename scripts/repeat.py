"""Read a repeated training of docs/follow-up.md, section 3: python scripts/repeat.py [FOLDER...]

The folders hold the answers.jsonl files of the two students trained with seed 1, as the run gives them.
Without a folder the published ones in results/exam-seed-1 are read. The first pair comes from results/exam.
Written before the answers of the second pair were opened. Prints markdown, and shows no score unless both
students sat exactly the exam's problems.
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

ROOT = Path(__file__).parent.parent
ARMS = ("files", "whole")
EXPECTED = (
    "`whole` again passes more than `files`, with a gap of at least 25 of 168, and again mostly in the "
    "practised kinds.",
    "We expect no clear difference in the new kinds.",
    "If the gap is below 10, or `files` is ahead, the first result was partly luck, and the first page will "
    "say so.",
)
"""What docs/follow-up.md said before the training, word for word."""


def read(folder: Path) -> list[Answer]:
    lines = [line for arm in ARMS for line in (folder / f"{arm}.jsonl").read_text().splitlines()]
    return [Answer(**json.loads(line)) for line in lines]


def missing(rows: Sequence[Answer], tasks: set[str]) -> list[str]:
    """Why these rows are not one full sitting of the exam by each student. Empty if they are."""
    out = []
    for arm in ARMS:
        seen = Counter(one.task for one in rows if one.arm == arm and one.passed is not None)
        if set(seen) != tasks or max(seen.values()) > 1:
            out.append(
                f"`{arm}`: {len(tasks - set(seen))} problems without a result, {sum(seen.values())} in all"
            )
    return out


def passed(rows: Sequence[Answer], arm: str) -> int:
    return sum(bool(one.passed) for one in rows if one.arm == arm)


def gap(rows: Sequence[Answer]) -> int:
    return passed(rows, "whole") - passed(rows, "files")


def p_value(chance: float) -> str:
    return "p < 0.001" if chance < 0.001 else f"p = {chance:.3f}"


def expectations(rows: Sequence[Answer]) -> list[str]:
    """What was expected, and whether it held. The numbers 25 and 10 stand in docs/follow-up.md."""
    split = parts(rows)
    practised, new = split["practised kinds"], split["kinds never practised"]
    went, unseen = gap(rows), compare(new, "whole", "files")
    held = went >= 25 and gap(practised) > gap(new)
    luck = "**It happened.**" if went < 10 else "**It did not happen.**"
    return [
        f'- "{EXPECTED[0]}" **{"Held" if held else "Did not hold"}**: the gap is {went}, of it '
        f"{gap(practised)} in the practised kinds and {gap(new)} in the new ones.",
        f'- "{EXPECTED[1]}" **{"Held" if unseen.chance >= 0.05 else "Did not hold"}**: only `whole` passed '
        f"{unseen.only_first}, only `files` passed {unseen.only_second}, {p_value(unseen.chance)}.",
        f'- "{EXPECTED[2]}" {luck}',
    ]


def markdown(first: Sequence[Answer], second: Sequence[Answer]) -> str:
    total = len({one.task for one in second})
    both = compare(second, "whole", "files")
    out = [
        f"**Second pair: `whole` {passed(second, 'whole')}, `files` {passed(second, 'files')} of {total}.** "
        f"Only `whole` passed {both.only_first}, only `files` passed {both.only_second}, exact McNemar, "
        f"two-sided, {p_value(both.chance)}. The first pair had {passed(first, 'whole')} and "
        f"{passed(first, 'files')}.",
        "",
        "| passed | `files`, first | `whole`, first | `files`, second | `whole`, second |",
        "| --- | --- | --- | --- | --- |",
    ]
    old, new = parts(first), parts(second)
    kinds = sorted({one.task.rpartition("-")[0] for one in second})
    for name in ("practised kinds", "kinds never practised", "work live", "work dead", "work none", *kinds):
        of = len({one.task for one in new[name]})
        cells = [f"{passed(pair[name], arm)}/{of}" for pair in (old, new) for arm in ARMS]
        out.append(f"| {name} | " + " | ".join(cells) + " |")
    went = [conduct(pair) for pair in (first, second)]
    cells = [f"{one[arm].redid_live_work}/{one[arm].live}" for one in went for arm in ARMS]
    out.append("| did live work again | " + " | ".join(cells) + " |")
    return "\n".join([*out, "", *expectations(second)])


def main() -> None:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("folders", nargs="*", type=Path)
    given = ask.parse_args()
    first = read(ROOT / "results/exam")
    second = load(given.folders) if given.folders else read(ROOT / "results/exam-seed-1")
    if wrong := missing(second, {one.task for one in first}):
        print("No score is shown: the two students did not each sit the exam's problems once.\n")
        print("\n".join(f"- {line}" for line in wrong))
        sys.exit(1)
    print(markdown(first, second))


if __name__ == "__main__":
    main()
