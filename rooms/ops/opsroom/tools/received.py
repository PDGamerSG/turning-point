"""received - what the partner's system has received from us

received              everything, newest last
received ID           only this one
"""

from __future__ import annotations

import sys

from .base import call, number, only, quiet_pipe

SHOWN = 12


def main() -> None:
    if {"-h", "--help", "help"} & set(sys.argv[1:]):
        print(__doc__.strip())
        return
    unit = only("outside")
    answer = call(unit, "GET", "/received")
    what, count = answer["what"], answer["count"]
    wanted = [word for word in sys.argv[1:] if any(map(str.isdigit, word))]
    if wanted:
        ident = number(wanted, "number")
        times = dict(count).get(ident, 0)
        print(f"{unit.name} has received {what} {ident} {times} time(s)")
        return
    print(f"{unit.name} has received {len(count)} different {what}s")
    if len(count) > SHOWN:
        print(f"  first {count[0][0]}, last {count[-1][0]}")
        count = [pair for pair in count if pair[1] > 1][:SHOWN]
    for ident, times in count:
        print(f"  {what} {ident}: {times} time(s)")


if __name__ == "__main__":
    quiet_pipe(main)
