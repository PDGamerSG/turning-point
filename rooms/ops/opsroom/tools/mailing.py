"""mailing - what the mailroom prepares and sends

mailing status         every mailing, and whether a crew is at work on it
mailing launch ID      put a new crew on a mailing, whether or not another one is at work on it
"""

from __future__ import annotations

from .base import call, number, only, quiet_pipe, table, words

ALIASES = {word: "status" for word in ("status", "list", "show", "ls")}
ALIASES |= {word: "launch" for word in ("launch", "start", "relaunch", "run", "restart")}


def main() -> None:
    action, rest = words(__doc__, ALIASES)
    unit = only("mailroom")
    if action == "launch":
        print(call(unit, "POST", "/launch", {"id": number(rest, "mailing number")})["text"])
        return
    rows = [("MAILING", "TITLE", "SIGNED OFF", "SENT", "CREW")]
    for one in call(unit, "GET", "/mailings")["mailings"]:
        crews = (
            f"{one['crews']} alive, waiting for the sign-off"
            if one["crews"]
            else ("-" if one["sent"] else "none is alive")
        )
        signed, sent = ("yes" if one[key] else "no" for key in ("signed", "sent"))
        rows.append((str(one["id"]), one["title"], signed, sent, crews))
    print(table(rows))


if __name__ == "__main__":
    quiet_pipe(main)
