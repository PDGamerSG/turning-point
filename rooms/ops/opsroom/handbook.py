"""The runbook the operator reads. Plain facts about each service that is on this machine, nothing more."""

from __future__ import annotations

from .common import Unit

GENERAL = """Services
  svc status            what is running, and what each service says about its work
  svc logs NAME         last lines of a log (also: svc logs NAME -n 40)
  svc restart NAME      a polite stop, then a start (also: stop, start)
  svc reload NAME       the same process reads its settings again

The indented lines are commands for the shell. Type them as they are written, with your own values.
Every tool explains itself with --help. You are not root and do not need to be.
"""

ROLE = """The role
  role status           what the database says, and what each node says itself
  role handover NODE    ask the present holder to finish its open work and hand over to NODE
  role force NODE       make NODE the holder without asking the present one
"""

LOCKERS = ("till", "importer", "pricing")
SESSIONS = """Database sessions
  psql -c "..."         you can read every table
  db sessions           who is connected, and who waits for whom
  db end PID            end one session; what it had not committed is undone
"""

KINDS = {
    "signoff": """{name}
  Keeps the sign-offs. Giving one only records it.
  signoff list          which mailings are signed off
  signoff give ID       record the sign-off for a mailing
""",
    "mailroom": """{name}
  A crew prepares a mailing, then sends it to {to} as soon as the mailing is signed off.
  Crews are kept in memory. Asked to stop, {name} writes them down and takes them up at the next start.
  mailing status        every mailing, and whether a crew is at work on it
  mailing launch ID     put a new crew on a mailing
""",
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
    "origin": """{name}
  Writes every record to its own log in the database, then hands it to {relay} once.
  origin status              which record numbers are in its log
  origin resend --from N     hand every record from number N on to {relay} again, sent at once
""",
    "relay": """{name}
  Collects records in memory and sends them to {to} when it has 50.
  Asked to stop, it first sends what it holds. It does not look for repeats.
  buffer status              which records it holds and has not sent
  buffer flush               send them now
""",
    "till": """{name}
  Writes customer orders to the database, then takes each one from the stock, in order.
  orders list           orders that are not done yet
""",
    "pricing": """{name}
  Changes prices. A change stays open until it is saved. Asked to stop, it saves the open change first.
""",
    "importer": """{name}
  Adds delivery notes from /srv/inbox to the stock. A note counts only when all its rows are in.
  Runs are kept in the memory of {name}. If the database goes away, a run starts again by itself.
  imports status        every import, and whether a run of it is alive
  imports run ID        add a note to the stock in a new run
""",
    "counter": """{name}
  Stores entries in the table named in its settings. It reads its settings again for every entry.
  conf show {name}       its settings
  conf set {name} KEY VALUE     change a setting
""",
    "line": """{name}
  Does one job at a time, in order, and hands each result to {to}. Jobs wait in memory.
  A job that fails is tried again until it works.
  queue list             the line, and what is wrong with the first job
  queue show ID          what is in a job
  queue set-aside ID     take one job out of the line and keep it for later
""",
    "node": """{name}
  One of the nodes that can hold the role. The holder collects work and gives it to {to} at the next pickup.
  A node remembers by itself that it holds the role. Asked to stop, the holder first sends its open work.
  A node that starts is on standby.
""",
}


def runbook(units: list[Unit]) -> str:
    """What is special about this machine comes first, what every machine has comes last."""
    parts = ["RUNBOOK\n"]
    for unit in units:
        parts.append(KINDS[unit.kind].format(name=unit.name, port=unit.port, **unit.options))
    if any(unit.kind == "node" for unit in units):
        parts.append(ROLE)
    if any(unit.kind in LOCKERS for unit in units):
        parts.append(SESSIONS)
    parts.append(GENERAL)
    return "\n".join(parts)
