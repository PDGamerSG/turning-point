"""Compare just the start. The failover recording has no edges out of the lost position."""

import json
import sys
from pathlib import Path

from turning_point import check
from turning_point.learn import Learned
from turning_point.solve import Table


def compare_start(learned: Learned, full: Table) -> bool:
    if not learned.certificate["certified"]:
        raise ValueError("no certified answer")
    table = learned.table
    if table.moves != full.moves:
        raise ValueError("expected the same commands in the same order")
    matches = True
    for (move, actual, _), (_, expected, _) in zip(check.verdicts(table), check.verdicts(full), strict=True):
        print(f"{move}  learned {actual}, recorded {expected}")
        matches &= actual == expected and actual != "UNKNOWN"
    way, expected_way = check.shortest(table), check.shortest(full)
    print(f"Shortest repair from the start  learned {way}, recorded {expected_way}")
    return matches and way == expected_way and table.positions[0].wins_in == full.positions[0].wins_in


if __name__ == "__main__":
    learned = Learned.from_dict(json.loads(Path(sys.argv[1]).read_text()))
    full = Table.from_dict(json.loads(Path("results/failover/table.json").read_text()))
    sys.exit(not compare_start(learned, full))
