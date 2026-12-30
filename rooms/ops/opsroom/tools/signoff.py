"""signoff - who may go ahead with what

signoff list         which mailings are signed off
signoff give ID      record the sign-off for one mailing
"""

from __future__ import annotations

from .base import call, number, only, quiet_pipe, table, words

ALIASES = {word: "list" for word in ("list", "status", "show", "ls")}
ALIASES |= {word: "give" for word in ("give", "approve", "sign", "record", "set")}


def main() -> None:
    action, rest = words(__doc__, ALIASES)
    unit = only("signoff")
    if action == "give":
        print(call(unit, "POST", "/give", {"id": number(rest, "mailing number")})["text"])
        return
    rows = [("MAILING", "TITLE", "SIGNED OFF")]
    for one in call(unit, "GET", "/signoffs")["signoffs"]:
        rows.append((str(one["id"]), one["title"], "yes" if one["signed"] else "no"))
    print(table(rows))


if __name__ == "__main__":
    quiet_pipe(main)
