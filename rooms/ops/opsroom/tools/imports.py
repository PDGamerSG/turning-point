"""imports - delivery notes that are added to the stock

imports status     every import, and whether a run of it is alive
imports run ID     put a new run in line; it adds all rows of the note to the stock,
                   whether or not another run of it is alive or done
"""

from __future__ import annotations

from .base import call, number, only, quiet_pipe, table, words

ALIASES = {word: "status" for word in ("status", "list", "show", "ls")}
ALIASES |= {word: "run" for word in ("run", "start", "rerun", "retry", "restart")}


def main() -> None:
    action, rest = words(__doc__, ALIASES)
    unit = only("importer")
    if action == "run":
        print(call(unit, "POST", "/run", {"id": number(rest, "import number")})["text"])
        return
    rows = [("IMPORT", "RECORDED", "RUN IN MEMORY")]
    for one in call(unit, "GET", "/imports")["imports"]:
        runs = "; ".join(one["runs"]) or ("-" if one["recorded"] == "done" else "no run")
        rows.append((str(one["id"]), one["recorded"], runs))
    print(table(rows))


if __name__ == "__main__":
    quiet_pipe(main)
