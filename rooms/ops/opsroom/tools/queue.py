"""queue - work that is done one job at a time, in order

queue list             the line, and what is wrong with the first job if it fails
queue show ID          what is in one job
queue set-aside ID     take one job out of the line and keep it in the table set_aside
"""

from __future__ import annotations

from .base import call, fail, number, only, quiet_pipe, words

ALIASES = {"list": "list", "status": "list", "ls": "list", "show": "show", "get": "show"}
ALIASES |= {word: "set-aside" for word in ("set-aside", "setaside", "skip", "park", "remove", "drop")}


def main() -> None:
    action, rest = words(__doc__, ALIASES)
    unit = only("line")
    if action == "set-aside":
        print(call(unit, "POST", "/set-aside", {"id": number(rest, "job number")})["text"])
        return
    state = call(unit, "GET", "/jobs")
    jobs = state["jobs"]
    if action == "show":
        ident = number(rest, "job number")
        job = next((job for job in jobs if job["id"] == ident), None)
        if job is None:
            fail(f"job {ident} is not in the line")
        print("\n".join(f"{key}: {value}" for key, value in job.items()))
        return
    print(f"{unit.name} has {len(jobs)} job(s) in its line, in memory")
    for place, job in enumerate(jobs[:12]):
        trouble = (
            f"  failed {state['tries']} times: {state['trouble']}" if place == 0 and state["trouble"] else ""
        )
        print(f"  {job['id']}{trouble}")


if __name__ == "__main__":
    quiet_pipe(main)
