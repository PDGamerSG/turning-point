"""batches - files that are built from requests and sent to a partner

batches list          every request, and what the worker has in memory for it
batches resume ID     let a paused run go on from where it is
batches resubmit ID   put a new run in line, from row 1, and set the line going;
                      a run that is already in the line stays there
"""

from __future__ import annotations

from .base import call, number, only, quiet_pipe, table, words

ALIASES = {"list": "list", "status": "list", "show": "list", "ls": "list"}
ALIASES |= {"resume": "resume", "continue": "resume", "unpause": "resume"}
ALIASES |= {"resubmit": "resubmit", "submit": "resubmit", "rerun": "resubmit", "retry": "resubmit"}


def main() -> None:
    action, rest = words(__doc__, ALIASES)
    unit = only("exporter")
    if action == "list":
        rows = [("REQUEST", "TITLE", "RECORDED", "RUN IN MEMORY")]
        for one in call(unit, "GET", "/requests")["requests"]:
            runs = "; ".join(one["runs"]) or ("-" if one["recorded"] == "sent" else "no run")
            rows.append((str(one["id"]), one["title"], one["recorded"], runs))
        print(table(rows))
    elif action == "resume":
        print(call(unit, "POST", "/resume", {"id": number(rest, "request number")})["text"])
    else:
        print(call(unit, "POST", "/submit", {"id": number(rest, "request number")})["text"])


if __name__ == "__main__":
    quiet_pipe(main)
