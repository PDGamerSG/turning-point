"""The table of incidents/others/LEARNED.md, from the files that the public run left behind."""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.append(str(ROOT))
from turning_point import check  # noqa: E402
from turning_point.solve import Table  # noqa: E402

FOUND, RECORDED = ROOT / "results/others/learned", ROOT / "results/others/course"
# From LEARNED-PREDICTION.md, written before the first run: states found, or None for "no answer".
PREDICTED = {number: 4 for number in range(1, 27)}
PREDICTED |= {7: 3, 8: 3, 10: 3, 21: 3, 22: 3, 23: 3, 24: 6, 2: None, 4: None}


def pairs(number: int) -> Counter:
    """(full table, learner) for every command, wherever the same commands and power cuts lead in both."""
    full, learned = (
        Table.from_dict(one.get("table", one))
        for one in (json.loads((at / f"{number:02}.json").read_text()) for at in (RECORDED, FOUND))
    )
    seen, count = {(0, 0)}, Counter()
    todo = list(seen)
    while todo:
        i, j = todo.pop()
        for a, b in zip(check.verdicts(full, i), check.verdicts(learned, j), strict=True):
            count[a[1], b[1]] += 1
        left, right = full.positions[i], learned.positions[j]
        for to in [(left.after_cut, right.after_cut), *((left.after[m], right.after[m]) for m in full.moves)]:
            if to not in seen:
                seen.add(to)
                todo.append(to)
    return count


def labs() -> list[dict]:
    rows = []
    for number in range(1, 27):
        path = FOUND / f"{number:02}.json"
        name = json.loads((RECORDED / f"{number:02}.json").read_text())["name"].removeprefix("linux-")
        proof = json.loads(path.read_text())["certificate"] if path.exists() else {}
        answered = bool(proof.get("certified"))
        predicted = PREDICTED[number]
        rows.append(
            {
                "name": name,
                "answered": answered,
                "states": proof.get("states") if answered else None,
                "machines": proof.get("machines"),
                "minutes": proof.get("seconds", 0) / 60,
                "told": proof.get("comparison"),
                "why_not": proof.get("why_not", []),
                "as_predicted": (proof["states"] if answered else None) == predicted,
            }
        )
    return rows


def table() -> str:
    lines = [
        "| Lab | States | Same word | Other word | Repairs differ | Copies | Minutes | As predicted |",
        "|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for lab in labs():
        number = lab["name"][:2]
        link = f"[{lab['name'].replace('-', ' ', 1)}](../../results/others/learned/{number}.json)"
        if not (FOUND / f"{number}.json").exists():
            link = lab["name"].replace("-", " ", 1)
        told = lab["told"]
        cells = [
            str(lab["states"]) if lab["answered"] else "no answer",
            *(
                [str(told[key]) for key in ("verdicts_agree", "same_future", "verdicts_differ")]
                if told and lab["answered"]
                else ["-"] * 3
            ),
            f"{lab['machines']:,}" if lab["machines"] else "-",
            f"{lab['minutes']:.0f}" if lab["minutes"] else "-",
            "yes" if lab["as_predicted"] else "**no**",
        ]
        lines.append(f"| {link} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


if __name__ == "__main__":
    print(table())
    rows = labs()
    compared = [lab["told"] for lab in rows if lab["answered"] and lab["told"]]
    print(f"\nanswered {sum(lab['answered'] for lab in rows)}, compared {len(compared)}")
    for key in ("verdicts_agree", "same_future", "verdicts_differ", "shortest_agree", "shortest_differ"):
        print(key, sum(one[key] for one in compared))
    both = sum((pairs(n) for n, lab in enumerate(rows, 1) if lab["told"]), Counter())
    print({k: v for k, v in both.items() if k[0] != k[1]})
    print("copies", sum(lab["machines"] or 0 for lab in rows), "hours", sum(r["minutes"] for r in rows) / 60)
