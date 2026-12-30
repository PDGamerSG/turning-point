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
WORK = {"live": "work still alive", "dead": "work already dead", "none": ""}
INCIDENTS = {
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
        else:
            place = {"service": "services", "partner received": "outside", "": "state"}.get(kind, "disk")
        found[place]["" if kind in ("service", "memory of") else kind, name] = value
    return {place: play.grouped(facts) for place, facts in found.items() if facts}


def follow(table: Table, at: int, first: str | None) -> list[str]:
    """`first`, and then the best commands until the position passes."""
    way = []
    while first and not table.positions[at].passes:
        way.append(first)
        at = table.positions[at].after[first]
        first = next(iter(table.best(at)), None)
    return way


def advised(table: Table) -> dict:
    """What copies of the disk alone recommend at the start, followed until it is solved there."""
    given = play.advice(table, 0)
    if given is None or not given.commands:
        silent = given is not None and given.worth == "silent"
        return {
            "way": [],
            "note": "No command wins in the disk copy." if silent else "It shows nothing wrong.",
        }
    after = table.positions[0].after
    lost = [one for one in given.commands if one in after and table.positions[after[one]].proven_lost]
    first = (lost or given.commands)[0]
    note = ""
    if len(given.commands) > 1:
        note = f"It rates {len(given.commands)} commands equally good."
        if lost:
            note += f" On the live machine {len(lost)} of them would lose. This is one."
    return {"way": follow(table, table.positions[0].after_cut, first), "note": note}


def shown(table: Table, title: str, story: str, names: dict[str, str]) -> dict:
    number = {move: at for at, move in enumerate(table.moves)}
    told = advised(table)
    return {
        "name": table.name,
        "title": title,
        "story": story,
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
        made.append(shown(table, f"{name} ({table.name})", story, {}))
    for path in sorted((ROOT / "results" / "incidents").glob("*.json")):
        table = play.load(path)
        names = {}
        for file in (ROOT / "incidents").glob("*/*.toml"):
            given = tomllib.loads(file.read_text())
            if given["name"] == table.name:
                names = {one["run"]: one["say"] for one in given["moves"] if isinstance(one, dict)}
                if wait := given.get("wait_seconds"):
                    names[f"sleep {wait}"] = "wait"
        made.append(shown(table, *INCIDENTS.get(table.name, (table.name, "")), names))
    return made


def page() -> str:
    text = json.dumps(tables(), ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    before, after = (ROOT / "scripts" / "view.html").read_text().split("/* TABLES */")
    return f"{before}const TABLES = {text};{after}"


if __name__ == "__main__":
    PAGE.write_text(page())
    print(f"{PAGE}: {PAGE.stat().st_size // 1024} KB")
