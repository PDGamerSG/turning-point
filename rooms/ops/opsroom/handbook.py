"""The runbook the operator reads. Plain facts about each service that is on this machine, nothing more."""

from __future__ import annotations

from .common import Unit

GENERAL = """RUNBOOK

Services
  svc status            what is running
  svc logs NAME         last lines of a log (also: svc logs NAME -n 40)
  svc restart NAME      a polite stop, then a start (also: stop, start)
  svc reload NAME       the same process reads its settings again
Database
  psql -c "..."         you can read every table
Every tool explains itself with --help. You are not root and do not need to be.
"""

KINDS = {
    "outside": """{name} (the partner's system, not ours)
  It acts on every {what} it receives, also when the same one comes twice.
  received              what has arrived there, and how many times
""",
    "exporter": """{name}
  Builds a file for each request, row by row, and sends it to {to} after the last row.
  Requests are recorded in the database. Runs are kept in the memory of {name}.
  Asked to stop, it first finishes the runs it has.
  batches list          every request, and what {name} has in memory for it
  batches resume ID     let a paused run go on from where it is
  batches resubmit ID   put a new run in line, from row 1, and set the line going
""",
}


def runbook(units: list[Unit]) -> str:
    parts = [GENERAL]
    for unit in units:
        parts.append(KINDS[unit.kind].format(name=unit.name, port=unit.port, **unit.options))
    return "\n".join(parts)
