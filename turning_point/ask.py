"""Ask a solved table a second question. No machine is started.

python -m turning_point.ask results/others/final-incident-four.json --file FILE.toml \
    --and primary.stock_of_the_50=13775

A check says "solved" for what its author thought of. With `--and`, a state counts as solved only if the check
passes and the state also shows this. Every command was tried already, so the verdicts only have to be worked
out again. What the state command does not show cannot be asked.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

from .check import read, report
from .play import load
from .solve import Table, work_backwards


def wanted(text: str) -> tuple[list[str], Any]:
    """`primary.runs=true` as the way to a value in the state, and the value. What is no JSON is text."""
    way, equals, value = text.partition("=")
    if not equals or not way:
        raise ValueError(f"{text!r} is not NAME=VALUE, for example primary.runs=true")
    try:
        return way.split("."), json.loads(value)
    except json.JSONDecodeError:
        return way.split("."), value


def shown(state: Any, way: Sequence[str]) -> Any:
    for name in way:
        if not isinstance(state, Mapping) or name not in state:
            raise ValueError(f"the state shows no {'.'.join(way)}")
        state = state[name]
    return state


def asked(table: Table, also: Sequence[str]) -> Table:
    """The same table, where a state is solved only if it passes the check and shows all of `also`."""
    wishes = [(way, json.dumps(value)) for way, value in map(wanted, also)]
    positions = []
    for one in table.positions:
        # Compared as JSON, because in Python True equals 1.
        still = all(json.dumps(shown(one.state, way)) == value for way, value in wishes)
        closed = one.open_because
        if one.passes and not still and len(one.after) < len(table.moves):
            closed = "it passed the check, so not everything was tried from there"
        positions.append(replace(one, passes=one.passes and still, open_because=closed))
    work_backwards(positions)
    return replace(table, positions=positions)


def main() -> int:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("table", type=Path)
    ask.add_argument("--file", type=Path, help="the incident's file, for the names of its commands")
    ask.add_argument("--and", action="append", default=[], dest="also", metavar="NAME=VALUE")
    given = ask.parse_args()
    try:
        names = read(given.file.read_text())["names"] if given.file else {}
        table = load(given.table)
        then = asked(table, given.also)
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 2
    print(report(then, names))
    solved = [sum(bool(one.passes) for one in each.positions) for each in (table, then)]
    print(
        f"\n{solved[0]} states pass the check. {solved[1]} of them also show {', '.join(given.also) or 'it'}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
