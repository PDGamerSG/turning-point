"""origin - the service that records everything first, in a lasting log

origin status              which record numbers are in its log
origin resend --from N     give the forwarder every record from number N on again,
                           and have it send at once; nothing checks for repeats
"""

from __future__ import annotations

from .base import call, number, only, quiet_pipe, words

ALIASES = {"status": "status", "list": "status", "show": "status", "resend": "resend", "replay": "resend"}


def main() -> None:
    action, rest = words(__doc__, ALIASES)
    unit = only("origin")
    if action == "status":
        state = call(unit, "GET", "/state")
        print(f"{unit.name} has recorded {state['count']} records, {state['first']} to {state['last']}")
    else:
        print(call(unit, "POST", "/resend", {"from": number(rest, "record number to start from")})["text"])


if __name__ == "__main__":
    quiet_pipe(main)
