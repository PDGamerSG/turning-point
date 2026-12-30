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
    if len(count) <= SHOWN:
        print(f"{unit.name} has received {len(count)} different {what}(s)")
        for ident, times in count:
            print(f"  {what} {ident}: {times} time(s)")
        return
    idents = [ident for ident, _ in count]
    print(f"{unit.name} has received {len(count)} different {what}s, the last one is {idents[-1]}")
    if answer["numbered"]:
        print(f"  the next number would be {idents[-1] + 1}")
    print(f"  more than once: {some([ident for ident, times in count if times > 1])}")
    if answer["numbered"]:
        print(
            f"  missing before {idents[-1]}: {some(sorted(set(range(idents[0], idents[-1])) - set(idents)))}"
        )


def some(idents: list[int]) -> str:
    shown = ", ".join(map(str, idents[:SHOWN]))
    return (shown + (f" and {len(idents) - SHOWN} more" if len(idents) > SHOWN else "")) or "none"


if __name__ == "__main__":
    quiet_pipe(main)
