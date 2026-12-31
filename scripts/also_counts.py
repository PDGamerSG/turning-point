"""A solved table, asked once more with one thing added to what counts as solved. Needs no machine.

python scripts/also_counts.py TABLE.json INCIDENT.toml primary.stock_of_the_50=13775

Somebody else's check can miss a loss that the state command shows. We never change their check. This keeps
every state, command and grade of the table as it was found. It only calls a state solved if it passes *and*
has the given value. Then it works backwards again, as the solver does.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from turning_point.check import read, verdicts
from turning_point.solve import Table, work_backwards


def ask_again(table: Table, path: str, wanted: object) -> tuple[int, int]:
    """Changes the table. Answers how many states passed, and how many of them have the value too."""
    passed = [one for one in table.positions if one.passes]
    for one in passed:
        value: object = one.state
        for key in path.split("."):
            value = value[key]
        one.passes = value == wanted
    work_backwards(table.positions)
    return len(passed), sum(bool(one.passes) for one in passed)


def main() -> None:
    table = Table.from_dict(json.loads(Path(sys.argv[1]).read_text()))
    names = read(Path(sys.argv[2]).read_text())["names"]
    path, _, value = sys.argv[3].partition("=")
    before = {move: word for move, word, _ in verdicts(table)}
    passed, still = ask_again(table, path, json.loads(value))
    print(f"{passed} states pass the check. {still} of them have {path} = {value}.\n")
    wide = max(len(names.get(move, move)) for move in table.moves)
    print(f"{'first command':{wide}}  by the check  if this counted too")
    for move, word, _ in verdicts(table):
        print(f"{names.get(move, move):{wide}}  {before[move]:12}  {word}")


if __name__ == "__main__":
    main()
