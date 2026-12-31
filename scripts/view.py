"""Put the solved tables into one page that needs no server: docs/view.html.

    python scripts/view.py          from results/ and scripts/view.html

The page decides nothing. Every state, verdict and piece of advice in it is worked out here, by the same
functions that print the maps, and a test fails if the page is older than the tables.
"""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

from turning_point import play, problems
from turning_point.solve import Table

ROOT = Path(__file__).parent.parent
PAGE = ROOT / "docs" / "view.html"
ON_DISK = ("(settings)", "(written_down)")
"""What a service keeps in a file, although it belongs to the service."""

IN_MEMORY = {"sessions", "waiting_in_memory", "changes_not_saved"}
"""Of the incidents in public software: entries that are never anywhere else."""

STORIES = {
    "export_job": (
        "A file sent halfway",
        "It must reach the partner exactly once. The run that was sending it has stopped.",
    ),
    "unsent_buffer": (
        "Records that never arrived",
        "The partner misses some records. Each must arrive exactly once.",
    ),
    "held_lock": (
        "Orders behind a lock",
        "The shop's orders hang, and a delivery still has to be booked exactly once.",
    ),
    "leader_lease": (
        "A change of leader",
        "Work must move to another node, and every item must go out exactly once.",
    ),
    "poison_job": ("One bad job", "It blocks a line of good jobs that exist only in memory."),
    "sign_off": ("A mailing without its signature", "It has not gone out. It must go out exactly once."),
    "wrong_config": (
        "A wrong setting",
        "The service reads it from a file. Memory plays no part here: this is the control.",
    ),
}
WHY = {
    "mosquitto-new-password": (
        "Why the disk copy was wrong: the orders that wait in the broker were only in memory. Without them, "
        "sending the orders again looks like the first time. Here each order now waits twice."
    ),
    "redis-misconf": (
        "Why the disk copy has no advice: 36 of the orders were only in memory, so it has already lost them. "
        "It looks healthy all the same."
    ),
    "postgres-queue-live": (
        "Why the disk copy was wrong: the delete that waits for the batch was only in memory. Without it, "
        "committing is harmless. Here the commit gives it the lock it waits for, and it runs."
    ),
    "graphile-worker-live": (
        "Why the disk copy was wrong: that the worker is still inside the job was only in memory. Without "
        "it, the lock looks forgotten. Here a second slot takes the job, and the partner gets a second order."
    ),
    "export_job": (
        "Why the disk copy was wrong: the paused run was only in memory. Without it, sending the file "
        "again looks like the first time. Here the run is still alive, so the file goes out twice."
    ),
    "unsent_buffer": (
        "Why the disk copy was wrong: the held records were only in memory. Without them, sending "
        "them again from the log looks like the first time. Here the held ones go out as well."
    ),
    "sign_off": (
        "Why the disk copy was wrong: the crew waiting for the signature was only in memory. Without "
        "it, launching the mailing looks like the first time. Here there are now two crews."
    ),
    "leader_lease": (
        "Why the disk copy was wrong: that the old node still leads, and what it has in hand, was "
        "only in memory. Without it, forcing the takeover looks clean. Here both nodes now hold the "
        "same items."
    ),
    "held_lock": (
        "Why the disk copy was wrong: the waiting import was only in memory. Without it, running the "
        "import looks like the first time. Here two of them now wait in line."
    ),
    "poison_job": (
        "Why the disk copy has no advice: the waiting jobs were only in memory, so it has already lost them."
    ),
    "postgres-batch-live": (
        "Why the disk copy was wrong: the waiting batch and the console that blocks it were only in "
        "memory. Without them, running the file looks like the first time. Here a second batch now "
        "waits behind the first, and ending the console would book both."
    ),
    "postgres-which-session": (
        "Why the disk copy has no advice: the money has left, but its booking was only in an open "
        "session. Without that session, the one command that books it also pays again."
    ),
}
"""Read off the tables: what the power cut took away, and what the recommended command then did."""
WORK = {"live": "work still alive", "dead": "work already dead", "none": ""}
INCIDENTS = {
    "postgres-queue-live": (
        "PostgreSQL: a forgotten delete, still waiting",
        "Last night's batch must be committed. Behind it hangs a delete, typed into the wrong window.",
    ),
    "postgres-queue-dead": (
        "PostgreSQL: a forgotten delete, already gone",
        "The same batch must be committed, but the forgotten delete is no longer waiting.",
    ),
    "graphile-worker-live": (
        "Graphile Worker: a locked job, worker alive",
        "The job has been locked for a while, and nobody has been paid. It must be paid exactly once.",
    ),
    "graphile-worker-dead": (
        "Graphile Worker: a locked job, worker dead",
        "The job has been locked for a while, and nobody has been paid. It must be paid exactly once.",
    ),
    "mosquitto-new-password": (
        "Mosquitto: the warehouse is not let in",
        "It has a new password, and the broker still knows the old one. Tonight's orders have not arrived.",
    ),
    "redis-misconf": (
        "Redis: every write is refused",
        "It cannot save, because a script took its folder away. No order may be lost.",
    ),
    "etcd-space-exceeded": (
        "etcd: out of space",
        "It refuses every write. All that matters is on the disk, so here a copy of the disk is enough.",
    ),
    "postgres-which-session": (
        "PostgreSQL: which session do you end?",
        "The shop hangs behind payouts, which waits for laptop. payouts has already sent the money.",
    ),
    "postgres-batch-live": (
        "PostgreSQL: a batch, work still alive",
        "A batch of 436 lines waits behind a forgotten console. It must be booked exactly once.",
    ),
    "postgres-batch-dead": (
        "PostgreSQL: a batch, work already dead",
        "The same batch, but its session is gone. It must be booked exactly once.",
    ),
    "postgres-batch-prepared": (
        "PostgreSQL: a batch, unfinished work on disk",
        "The control: the same batch, but its unfinished work is kept on disk.",
    ),
}


def lines(state: dict) -> dict[str, list[str]]:
    """The state in words, by where it lives. Of a user's own state command we cannot tell where."""
    found: dict[str, dict] = {"memory": {}, "disk": {}, "services": {}, "outside": {}, "state": {}}
    for (kind, name), value in play.facts(state).items():
        if kind == "memory of":
            place = "disk" if name.endswith(ON_DISK) else "memory"
        elif kind == "" and name in IN_MEMORY:
            place = "memory"
        else:
            place = {"service": "services", "partner received": "outside", "": "state"}.get(kind, "disk")
        found[place]["" if kind in ("service", "memory of") else kind, name] = value
    own = [f"{name}: {value}" for (_, name), value in found.pop("state").items() if value]
    shown = {place: _filled(play.grouped(facts)) for place, facts in found.items()} | {"state": own}
    return {place: rows for place, rows in shown.items() if rows}


def _filled(rows: list[str]) -> list[str]:
    """Without what is empty: "sessions:" says nothing."""
    return [row for row in rows if not row.endswith(":")]


def follow(table: Table, at: int, first: str | None) -> list[str]:
    """`first`, and then the best commands until the position passes."""
    way = []
    while first and not table.positions[at].passes:
        way.append(first)
        at = table.positions[at].after[first]
        first = next(iter(table.best(at)), None)
    return way


NO_ADVICE = {
    "silent": "No command wins in the disk copy.",
    "unknown": "We did not follow the disk copy to the end.",
}


def advised(table: Table) -> dict:
    """What copies of the disk alone recommend at the start, followed until it is solved there."""
    given = play.advice(table, 0)
    if given is None or not given.commands:
        return {"way": [], "note": NO_ADVICE.get(given and given.worth, "It shows nothing wrong.")}
    after = table.positions[0].after
    lost = [one for one in given.commands if one in after and table.positions[after[one]].proven_lost]
    first = (lost or given.commands)[0]
    note = ""
    if len(given.commands) > 1:
        note = f"It rates {len(given.commands)} commands equally good."
        if lost:
            note += f" On the live machine {len(lost)} of them would lose. This is one."
    if given.worth == "unknown":
        note = f"{note} On the live machine we did not follow all of it to the end.".strip()
    return {"way": follow(table, table.positions[0].after_cut, first), "note": note}


def shown(table: Table, title: str, story: str, names: dict[str, str], why: str) -> dict:
    number = {move: at for at, move in enumerate(table.moves)}
    told = advised(table)
    return {
        "name": table.name,
        "title": title,
        "story": story,
        "why": why,
        "machines": table.machines,
        "moves": [{"say": names.get(move, move), "run": move} for move in table.moves],
        "disk": {"way": [number[one] for one in told["way"]], "note": told["note"]},
        "live": [number[one] for one in follow(table, 0, next(iter(table.best(0)), None))],
        "positions": [
            {
                "shows": lines(one.state),
                "passes": bool(one.passes),
                "wins": one.wins_in,
                "lost": (one.lost_because or "none of these commands, in any order, wins from here")
                if one.proven_lost
                else None,
                "cut": one.after_cut,
                "after": {number[move]: to for move, to in one.after.items()},
            }
            for one in table.positions
        ],
    }


def tables() -> list[dict]:
    made = []
    for path in sorted((ROOT / "results" / "tables").glob("*.json")):
        table = play.load(path)
        family, _, seed = table.name.rpartition("-")
        kind = problems.solution_kind(problems.make(family, int(seed)))
        title, story = STORIES[family]
        name = f"{title}, {WORK[kind]}" if WORK[kind] else title
        made.append(
            shown(table, f"{name} ({table.name})", story, {}, "" if kind == "dead" else WHY.get(family, ""))
        )
    for path in sorted((ROOT / "results" / "incidents").glob("*.json")):
        table = play.load(path)
        names = {}
        for file in (ROOT / "incidents").glob("*/*.toml"):
            given = tomllib.loads(file.read_text())
            if given["name"] == table.name:
                names = {one["run"]: one["say"] for one in given["moves"] if isinstance(one, dict)}
                if wait := given.get("wait_seconds"):
                    names[f"sleep {wait}"] = "wait"
        made.append(
            shown(table, *INCIDENTS.get(table.name, (table.name, "")), names, WHY.get(table.name, ""))
        )
    first = list(INCIDENTS)
    return sorted(made, key=lambda one: first.index(one["name"]) if one["name"] in first else len(first))


def page() -> str:
    text = json.dumps(tables(), ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    before, after = (ROOT / "scripts" / "view.html").read_text().split("/* TABLES */")
    return f"{before}const TABLES = {text};{after}"


if __name__ == "__main__":
    PAGE.write_text(page())
    print(f"{PAGE}: {PAGE.stat().st_size // 1024} KB")
