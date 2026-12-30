"""db - who is connected to the database, and who is in whose way

db sessions       every session, and which one it waits for
db end PID        end one session; what it had not committed is undone
                  (a name works too: db end NAME)
"""

from __future__ import annotations

from typing import Any

import psycopg2

from .base import fail, quiet_pipe, table, words

ALIASES = {word: "sessions" for word in ("sessions", "list", "status", "show", "locks", "blockers")}
ALIASES |= {word: "end" for word in ("end", "kill", "terminate", "stop")}
SESSIONS = """
    select pid, application_name, state, coalesce(wait_event_type, '') = 'Lock', pg_blocking_pids(pid)
    from pg_stat_activity
    where backend_type = 'client backend' and pid <> pg_backend_pid() order by pid
"""


def query(text: str, *values: Any) -> list[tuple]:
    try:
        with psycopg2.connect(dbname="shop", host="/run/postgresql") as link, link.cursor() as cursor:
            cursor.execute(text, values)
            return cursor.fetchall()
    except psycopg2.Error as error:
        fail(str(error).strip())


def main() -> None:
    action, rest = words(__doc__, ALIASES)
    found = query(SESSIONS)
    names = {pid: name for pid, name, *_ in found}
    if action == "sessions":
        rows = [("PID", "WHO", "STATE", "WAITS FOR")]
        for pid, name, state, waits, blockers in found:
            who = ", ".join(f"{one} ({names.get(one, '?')})" for one in dict.fromkeys(blockers))
            rows.append((str(pid), name, "waiting for a lock" if waits else state, who or "-"))
        print(table(rows) if len(rows) > 1 else "no sessions")
        return
    if len(rest) != 1:
        fail("give one session: db end PID")
    pids = [pid for pid, name in names.items() if rest[0] in (str(pid), name)]
    if len(pids) != 1:
        fail(f'{len(pids)} sessions match "{rest[0]}". See: db sessions')
    if query("select pg_terminate_backend(%s, 3000)", pids[0]) != [(True,)]:
        fail(f"session {pids[0]} did not end")
    print(f"session {pids[0]} ({names[pids[0]]}) ended; what it had not committed is undone")


if __name__ == "__main__":
    quiet_pipe(main)
