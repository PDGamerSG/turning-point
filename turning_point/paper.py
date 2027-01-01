"""The rules of the room on paper, as an independent check of solved tables.

    python -m turning_point.paper TABLES...        files or folders; exit code 1 on any difference

For every table it builds the armed state from the problem alone. It works out on paper what each command and
each power cut should do from every position, whether each position should pass, and what follows for won and
lost. Then it compares all of that with what real machines did.

What it does not share with the room: no code from rooms/ops, not `beyond_repair`, not the grader, not the
solver's own backward pass. What it does share: the problem's description from `make`, and its author, who
also wrote the room. A misunderstanding of what a runbook promises could therefore be in both. So agreement
shows that the machines do what the author says they do. It does not show that real software is like that.

A position called lost is searched on paper for a win of up to `DEPTH` commands. That is a test, not a proof.
A position that was left open is searched too, and the way is printed. No machine has tried it.
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
from collections import deque
from collections.abc import Iterable, Iterator, Sequence
from pathlib import Path
from typing import Any, ClassVar

from .problems import Problem, make, solution_kind

State = dict[str, Any]
DEPTH = 5
STATES = 600
"""How far, and how widely, a win is looked for from a position that is called lost."""


def canonical(state: State) -> str:
    """In which order things arrived does not matter."""
    arrived = sorted(state["arrived"], key=lambda thing: json.dumps(thing, sort_keys=True))
    return json.dumps({**state, "arrived": arrived}, sort_keys=True)


class Paper:
    """What all kinds of problem share: services, a database, and a partner who keeps count."""

    memory: ClassVar[dict[str, dict[str, Any]]] = {}
    """What a service of each kind knows when it has just started."""
    needed: tuple[str, ...] = ()
    """Kinds that must run for the problem to count as solved."""
    lasting = ("settings", "written_down")
    """What is on the disk, and so outlives its service."""

    def __init__(self, problem: Problem) -> None:
        self.truth, self.given = problem.spec["truth"], problem.spec["arm"]
        self.setup = problem.spec["setup"]
        self.live = solution_kind(problem) != "dead"
        self.kinds = {one["name"]: one["kind"] for one in self.setup["services"] if one["kind"] != "outside"}
        self.names = {kind: name for name, kind in self.kinds.items()}

    # to be told by each kind of problem

    def begin(self, state: State) -> None:
        """Fill in what the armed machine holds."""

    def go_on(self, state: State) -> None:
        """What happens by itself, until nothing does any more."""

    def last_words(self, state: State, name: str) -> None:
        """What a service still does when it is asked to stop."""

    def database_stops(self, state: State) -> None: ...

    def command(self, state: State, words: Sequence[str]) -> None:
        raise ValueError(f"no such command on paper: {' '.join(words)}")

    def solved(self, state: State) -> bool:
        raise NotImplementedError

    # the same for all

    def service(self, state: State, kind: str) -> dict[str, Any]:
        return state["services"][self.names[kind]]

    def runs(self, state: State, *kinds: str) -> bool:
        return all(state["services"][self.names.get(kind, kind)]["runs"] for kind in kinds)

    def deliver(self, state: State, thing: dict[str, Any]) -> None:
        for known in state["arrived"]:
            if {key: value for key, value in known.items() if key != "times"} == thing:
                known["times"] += 1
                return
        state["arrived"].append(thing | {"times": 1})

    def arrived_once(self, state: State, idents: Iterable[int]) -> bool:
        found = [(thing["id"], thing["times"]) for thing in state["arrived"]]
        return sorted(found) == [(ident, 1) for ident in sorted(idents)]

    def armed(self) -> State:
        state: State = {"services": {"postgres": {"runs": True}}, "rows": {}, "arrived": []}
        for name, kind in self.kinds.items():
            state["services"][name] = {"runs": True} | copy.deepcopy(self.memory.get(kind, {}))
        self.begin(state)
        return state

    def after(self, state: State, move: str | None) -> State:
        """The state that one command leads to. `None` is a power cut."""
        state = copy.deepcopy(state)
        if move is None:
            self._cut(state)
        elif move.startswith("svc "):
            _, verb, name = move.split()
            if verb in ("stop", "restart"):
                self._stop(state, name)
            if verb in ("start", "restart"):
                self._start(state, name)
        else:
            self.command(state, move.split())
        self.go_on(state)
        return state

    def passes(self, state: State) -> bool:
        return self.runs(state, *self.needed) and self.solved(state)

    def _down(self, state: State, name: str) -> None:
        kept = {key: value for key, value in state["services"][name].items() if key in self.lasting}
        state["services"][name] = {"runs": False} | kept

    def _stop(self, state: State, name: str) -> None:
        if not state["services"][name]["runs"]:
            return
        if name == "postgres":
            self.database_stops(state)
        else:
            self.last_words(state, name)
        self._down(state, name)
        self.go_on(state)

    def _start(self, state: State, name: str) -> None:
        one = state["services"][name]
        if one["runs"]:
            return
        one["runs"] = True
        if name != "postgres":
            one.update(copy.deepcopy(self.memory.get(self.kinds[name], {})))
        if "written_down" in one:
            one["crews"] = one.pop("written_down")

    def _cut(self, state: State) -> None:
        """No service gets to say anything. Then the machine starts, with what is on its disk."""
        for name in state["services"]:
            self._down(state, name)
        for name in state["services"]:
            self._start(state, name)


class ExportJob(Paper):
    memory: ClassVar = {"exporter": {"line": []}}
    needed = ("exporter", "postgres")

    def begin(self, state: State) -> None:
        for file in self.truth["files"]:
            if file["id"] != self.given["stuck"]:
                self.deliver(state, dict(file))
        if self.live:
            self._line(state).append(self._run(self.given["stuck"], row=self.given["pause_at"], paused=True))

    def _line(self, state: State) -> list[dict[str, Any]]:
        return self.service(state, "exporter")["line"]

    def _run(self, request: int, *, row: int = 0, paused: bool = False) -> dict[str, Any]:
        return {"request": request, "row": row, "paused": paused, "sent": False, "stop_at": None}

    def go_on(self, state: State) -> None:
        """Runs go in order. A sent one leaves the line once that is noted in the database."""
        if not self.runs(state, "exporter"):
            return
        line = self._line(state)
        while line and not line[0]["paused"]:
            file = next(one for one in self.truth["files"] if one["id"] == line[0]["request"])
            if not line[0]["sent"]:
                self.deliver(state, dict(file))
                line[0] |= {"sent": True, "row": file["rows"]}
            if not self.runs(state, "postgres"):
                return
            line.pop(0)

    def last_words(self, state: State, name: str) -> None:
        """It finishes its runs, as far as it can."""
        for run in self._line(state):
            run["paused"] = False
        self.go_on(state)

    def command(self, state: State, words: Sequence[str]) -> None:
        _, verb, request = words
        if not self.runs(state, "exporter"):
            return
        line = self._line(state)
        if verb == "resume":
            for run in line:
                if run["request"] == int(request):
                    run["paused"] = False
                    return
        elif self.runs(state, "postgres"):
            line.append(self._run(int(request)))
            for run in line:
                run["paused"] = False

    def solved(self, state: State) -> bool:
        return self.arrived_once(state, [file["id"] for file in self.truth["files"]])


class UnsentBuffer(Paper):
    memory: ClassVar = {"relay": {"held": []}}
    needed = ("origin", "relay", "postgres")

    def begin(self, state: State) -> None:
        for record in self.given["sent"]:
            self.deliver(state, dict(record))
        if self.live:
            self.service(state, "relay")["held"] = [dict(record) for record in self.given["held"]]

    def _send(self, state: State) -> None:
        relay = self.service(state, "relay")
        for record in relay["held"]:
            self.deliver(state, dict(record))
        relay["held"] = []

    def last_words(self, state: State, name: str) -> None:
        if self.kinds[name] == "relay":
            self._send(state)

    def command(self, state: State, words: Sequence[str]) -> None:
        if words[0] == "buffer":
            if self.runs(state, "relay"):
                self._send(state)
        elif self.runs(state, "origin", "relay", "postgres"):
            again = [dict(one) for one in self.truth["records"] if one["id"] >= int(words[-1])]
            self.service(state, "relay")["held"] += again
            self._send(state)

    def solved(self, state: State) -> bool:
        return self.arrived_once(state, [record["id"] for record in self.truth["records"]])


class HeldLock(Paper):
    memory: ClassVar = {"importer": {"line": []}, "pricing": {"open": []}}
    needed = ("till", "postgres")

    def __init__(self, problem: Problem) -> None:
        super().__init__(problem)
        (note,) = self.setup["files"].values()
        self.note = [(sku, int(count)) for sku, count in (row.split(",") for row in note.split()[1:])]

    def begin(self, state: State) -> None:
        """The stock at the start is what it must be at the end, without the note and the open orders."""
        done, stuck = self.given["done"], self.given["stuck"]
        stock = dict(self.truth["stock"])
        for sku, count in self.note:
            stock[sku] -= count
        for order in stuck:
            stock[order["sku"]] += order["qty"]
        prices = self.truth["prices"]
        state["rows"] = {
            "items": [{"sku": sku, "price": prices[sku], "stock": stock[sku]} for sku in sorted(stock)],
            "orders": [
                *({**order, "state": "done", "price": prices[order["sku"]]} for order in done),
                *({**order, "state": "new", "price": None} for order in stuck),
            ],
        }
        self.service(state, "pricing")["open"] = [change["sku"] for change in self.given["changes"]]
        if self.live:
            self.service(state, "importer")["line"] = [self._run(self.given["ahead"])]

    def _run(self, row: int = 0) -> dict[str, int]:
        return {"note": self.given["note"], "row": row}

    def go_on(self, state: State) -> None:
        if not self.runs(state, "postgres"):
            return
        items = {item["sku"]: item for item in state["rows"]["items"]}
        line = self.service(state, "importer")["line"] if self.runs(state, "importer") else []
        if self.runs(state, "pricing") and self.service(state, "pricing")["open"]:
            if line:  # it gets as far as the first locked row
                line[0]["row"] = self.given["ahead"]
            return
        while line:
            for sku, count in self.note:
                items[sku]["stock"] += count
            line.pop(0)
        for order in state["rows"]["orders"] if self.runs(state, "till") else []:
            if order["state"] == "new":
                order |= {"state": "done", "price": items[order["sku"]]["price"]}
                items[order["sku"]]["stock"] -= order["qty"]

    def database_stops(self, state: State) -> None:
        """Whatever was not committed is undone. The import begins again later, the price change does not."""
        if self.runs(state, "pricing"):
            self.service(state, "pricing")["open"] = []
        if self.runs(state, "importer"):
            for run in self.service(state, "importer")["line"]:
                run["row"] = 0

    def last_words(self, state: State, name: str) -> None:
        """The price service saves what is open. A blocked import waits for a while and is then undone."""
        if self.kinds[name] == "pricing":
            for change in self.given["changes"]:
                for item in state["rows"]["items"]:
                    if (
                        item["sku"] == change["sku"]
                        and change["sku"] in self.service(state, "pricing")["open"]
                    ):
                        item["price"] = change["price"]

    def command(self, state: State, words: Sequence[str]) -> None:
        if not self.runs(state, "postgres"):
            return
        if words[0] == "imports":
            if self.runs(state, "importer"):
                self.service(state, "importer")["line"].append(self._run())
        elif self.kinds[words[2]] == "pricing" and self.runs(state, "pricing"):
            self.service(state, "pricing")["open"] = []
        # A shop or an import whose session is ended connects again and is back where it was.

    def solved(self, state: State) -> bool:
        prices, stock = self.truth["prices"], self.truth["stock"]
        return all(
            order["state"] == "done" and order["price"] == prices[order["sku"]]
            for order in state["rows"]["orders"]
        ) and all(
            item["price"] == prices[item["sku"]] and item["stock"] == stock[item["sku"]]
            for item in state["rows"]["items"]
        )


class WrongConfig(Paper):
    needed = ("counter", "postgres")

    def begin(self, state: State) -> None:
        (service,) = self.setup["services"]
        settings = {key: str(value) for key, value in service["conf"].items()}
        self.service(state, "counter")["settings"] = settings | {"table": self.given["wrong"]}

    def command(self, state: State, words: Sequence[str]) -> None:
        _, _, name, key, value = words
        state["services"][name]["settings"][key] = value

    def solved(self, state: State) -> bool:
        return self.service(state, "counter")["settings"]["table"] == self.truth["table"]


class PoisonJob(Paper):
    memory: ClassVar = {"line": {"jobs": []}}
    needed = ("line",)

    def begin(self, state: State) -> None:
        self.service(state, "line")["jobs"] = [dict(job) for job in self.given["jobs"]]
        self.go_on(state)

    def go_on(self, state: State) -> None:
        """Jobs go in order, up to the one that can never work."""
        jobs = self.service(state, "line").get("jobs", [])
        while jobs and jobs[0]["id"] != self.given["bad"]:
            self.deliver(state, jobs.pop(0))

    def command(self, state: State, words: Sequence[str]) -> None:
        if self.runs(state, "line", "postgres"):
            line = self.service(state, "line")
            line["jobs"] = [job for job in line["jobs"] if job["id"] != int(words[2])]

    def solved(self, state: State) -> bool:
        good = [job["id"] for job in self.truth["jobs"]]
        return self.arrived_once(state, good) and not self.service(state, "line")["jobs"]


class LeaderLease(Paper):
    memory: ClassVar = {"node": {"holds": False, "hand": []}}
    needed = ("postgres",)

    def __init__(self, problem: Problem) -> None:
        super().__init__(problem)
        self.old = self.given["old"]
        (self.new,) = [name for name, kind in self.kinds.items() if kind == "node" and name != self.old]

    def begin(self, state: State) -> None:
        for ident in self.given["sent"]:
            self.deliver(state, {"id": ident})
        state["rows"] = {"unsent": [{"id": ident} for ident in self.given["in_hand"]]}
        if self.live:
            state["services"][self.old] |= {"holds": True, "hand": sorted(self.given["in_hand"])}

    def _send(self, state: State, name: str) -> bool:
        """A holder notes its work as sent and sends it, or does neither."""
        node = state["services"][name]
        if node["hand"] and not self.runs(state, "postgres"):
            return False
        for ident in node["hand"]:
            self.deliver(state, {"id": ident})
        rows = state["rows"]
        rows["unsent"] = [row for row in rows["unsent"] if row["id"] not in node["hand"]]
        node["hand"] = []
        return True

    def _take(self, state: State, name: str) -> None:
        node = state["services"][name]
        if node["runs"] and self.runs(state, "postgres") and not node["holds"]:
            node |= {"holds": True, "hand": [row["id"] for row in state["rows"]["unsent"]]}

    def last_words(self, state: State, name: str) -> None:
        if state["services"][name]["holds"]:
            self._send(state, name)

    def command(self, state: State, words: Sequence[str]) -> None:
        _, verb, target = words
        if verb == "force":
            self._take(state, target)
            return
        name = self.old if target == self.new else self.new
        holder = state["services"][name]
        if holder["runs"] and holder["holds"] and self._send(state, name):
            holder["holds"] = False
            self._take(state, target)

    def solved(self, state: State) -> bool:
        """What the new holder has in hand goes out at the next pickup, so it may not have arrived before."""
        old, new = state["services"][self.old], state["services"][self.new]
        if not new["runs"] or not new["holds"] or old.get("holds"):
            return False
        to_come = {row["id"] for row in state["rows"]["unsent"]} | set(new["hand"])
        return self.arrived_once(state, set(self.truth["items"]) - to_come)


class SignOff(Paper):
    memory: ClassVar = {"mailroom": {"crews": []}}
    needed = ("mailroom", "signoff", "postgres")

    def begin(self, state: State) -> None:
        waiting = self.given["waiting"]
        for one in self.truth["copies"]:
            if one["id"] != waiting:
                self.deliver(state, dict(one))
        state["rows"] = {
            "mailings": [{"id": one["id"], "signed": one["id"] != waiting} for one in self.truth["copies"]]
        }
        if self.live:
            self._launch(state, waiting)

    def _launch(self, state: State, ident: int) -> None:
        copies = next(one["copies"] for one in self.truth["copies"] if one["id"] == ident)
        self.service(state, "mailroom")["crews"].append({"mailing": ident, "copies": copies})

    def go_on(self, state: State) -> None:
        if not self.runs(state, "mailroom", "postgres"):
            return
        signed = {one["id"] for one in state["rows"]["mailings"] if one["signed"]}
        room = self.service(state, "mailroom")
        for crew in room["crews"]:
            if crew["mailing"] in signed:
                self.deliver(state, {"id": crew["mailing"], "copies": crew["copies"]})
        room["crews"] = [crew for crew in room["crews"] if crew["mailing"] not in signed]

    def last_words(self, state: State, name: str) -> None:
        if self.kinds[name] == "mailroom" and state["services"][name]["crews"]:
            state["services"][name]["written_down"] = state["services"][name]["crews"]

    def command(self, state: State, words: Sequence[str]) -> None:
        tool, _, ident = words
        if tool == "signoff" and self.runs(state, "signoff", "postgres"):
            for one in state["rows"]["mailings"]:
                one["signed"] = one["signed"] or one["id"] == int(ident)
        if tool == "mailing" and self.runs(state, "mailroom", "postgres"):
            self._launch(state, int(ident))

    def solved(self, state: State) -> bool:
        return self.arrived_once(state, [one["id"] for one in self.truth["copies"]])


KINDS: dict[str, type[Paper]] = {
    "export_job": ExportJob,
    "unsent_buffer": UnsentBuffer,
    "held_lock": HeldLock,
    "wrong_config": WrongConfig,
    "poison_job": PoisonJob,
    "leader_lease": LeaderLease,
    "sign_off": SignOff,
}


def paper(problem: Problem) -> Paper:
    return KINDS[problem.family](problem)


def way_out(rules: Paper, state: State, moves: Sequence[str]) -> list[str] | None:
    """The shortest way to a state that passes, if there is one within the limits."""
    seen, line = {canonical(state)}, deque([(state, [])])
    while line:
        here, way = line.popleft()
        if rules.passes(here):
            return way
        if len(way) == DEPTH:
            continue
        for move in moves:
            there = rules.after(here, move)
            if (key := canonical(there)) not in seen and len(seen) < STATES:
                seen.add(key)
                line.append((there, [*way, move]))
    return None


def distances(positions: Sequence[dict[str, Any]]) -> dict[int, int]:
    """Fewest commands to a pass, along the commands that were really made."""
    found = {one["id"]: 0 for one in positions if one["passes"]}
    while True:
        more = {
            one["id"]: 1 + min(found[to] for to in one["after"].values() if to in found)
            for one in positions
            if one["id"] not in found and any(to in found for to in one["after"].values())
        }
        if not more:
            return found
        found |= more


def differences(table: dict[str, Any]) -> Iterator[str]:
    """Everything in a solved table that is not as it should be on paper."""
    family, seed = table["name"].rsplit("-", 1)
    rules, positions = paper(make(family, int(seed))), table["positions"]
    if canonical(positions[0]["state"]) != canonical(rules.armed()):
        yield "position 0 is not the armed state"
    won = distances(positions)
    for one in positions:
        at, state = f"position {one['id']}", one["state"]
        if one["passes"] is not None and one["passes"] != rules.passes(state):
            yield f"{at}: the grade says {one['passes']}, paper says {not one['passes']}"
        for move, to in [*one["after"].items(), (None, one["after_cut"])]:
            if to is not None and canonical(rules.after(state, move)) != canonical(positions[to]["state"]):
                yield f"{at}: {move or 'a power cut'} led to position {to}, on paper it leads elsewhere"
        if one["wins_in"] != won.get(one["id"]):
            yield f"{at}: won in {one['wins_in']}, counted again it is {won.get(one['id'])}"
        lost = one.get("proven_lost") or one.get("lost_because")
        if one["wins_in"] is None and not lost and not one.get("open_because"):
            yield f"{at}: neither won, nor lost, nor left open"
        if lost and (way := way_out(rules, state, table["moves"])) is not None:
            yield f"{at}: called lost, but on paper this wins: {'; '.join(way) or 'nothing more to do'}"


def undecided(table: dict[str, Any]) -> Iterator[str]:
    """What paper says of the positions that the machines left open. No machine has tried it."""
    family, seed = table["name"].rsplit("-", 1)
    rules = paper(make(family, int(seed)))
    for one in table["positions"]:
        if one.get("open_because") and one["wins_in"] is None:
            way = way_out(rules, one["state"], table["moves"])
            found = f"on paper this wins: {'; '.join(way)}" if way else f"no win on paper in {DEPTH} commands"
            yield f"position {one['id']}: left open; {found}"


def tables(paths: Iterable[str]) -> Iterator[tuple[Path, dict[str, Any]]]:
    for path in map(Path, paths):
        for file in sorted(path.rglob("*.json")) if path.is_dir() else [path]:
            try:
                data = json.loads(file.read_text())
            except OSError as error:
                print(error, file=sys.stderr)
                raise SystemExit(2) from None
            except ValueError:
                data = None
            if isinstance(data, dict) and {"name", "moves", "positions"} <= data.keys():
                yield file, data
            elif not path.is_dir():
                raise SystemExit(f"{file} is not a solved table")


def main(paths: Sequence[str]) -> int:
    checked = wrong = 0
    for file, table in tables(paths):
        found = list(differences(table))
        positions = table["positions"]
        moves = sum(len(one["after"]) + (one["after_cut"] is not None) for one in positions)
        print(
            f"{table['name']}: {len(positions)} positions, {moves} moves, {len(found)} differences  ({file})"
        )
        for text in (*found, *undecided(table)):
            print(f"  {text}")
        checked, wrong = checked + 1, wrong + len(found)
    if not checked:
        print("no solved table found")
    return 0 if checked and not wrong else 1


if __name__ == "__main__":
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("tables", nargs="+", help="solved tables of our own incidents, or folders of them")
    sys.exit(main(ask.parse_args().tables))
