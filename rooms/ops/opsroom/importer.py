"""Adds delivery notes to the stock. One note is one transaction; the run is only in this process."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

from .common import INBOX
from .service import Answer, Database, Refused, Service, Unreachable, main


@dataclass
class Run:
    note: int
    rows: list[tuple[str, int]]
    done: int = 0


class Importer(Service):
    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.line: list[Run] = []
        self.routes = {"GET /imports": self.imports, "POST /run": self.run_note}

    def says(self) -> str:
        with self.changed:
            runs = [
                f"run of {run.note} is alive, {run.done} of {len(run.rows)} rows done" for run in self.line
            ]
        return "; ".join(runs) or "no run is alive"

    def memory(self) -> dict[str, Any]:
        with self.changed:
            return {"line": [{"note": run.note, "row": run.done} for run in self.line]}

    def imports(self, _: dict[str, Any]) -> Answer:
        rows = self.ask_database("select id, state from imports order by id")
        with self.changed:
            runs: dict[int, list[str]] = {}
            for run in self.line:
                text = f"alive, {run.done} of {len(run.rows)} rows done"
                runs.setdefault(run.note, []).append(text)
        return 200, {"imports": [{"id": i, "recorded": s, "runs": runs.get(i, [])} for i, s in rows]}

    def run_note(self, given: dict[str, Any]) -> Answer:
        note = int(given["id"])
        path = INBOX / f"{note}.csv"
        if not path.exists():
            raise Refused(f"there is no delivery note {path}")
        # Asked first, so that a run is either taken with this answer or not taken at all.
        self.ask_database("update imports set state = 'running' where id = %s", note)
        pairs = [line.split(",") for line in path.read_text().splitlines()[1:]]
        with self.changed:
            self.line.append(Run(note, [(sku, int(count)) for sku, count in pairs]))
            place = len(self.line)
            self.changed.notify_all()
        self.say(f"import {note}: new run, number {place} in line")
        return 202, {"text": f"new run of import {note} is number {place} in line"}

    def work(self) -> None:
        database = Database(self.name)
        while True:
            with self.changed:
                self.changed.wait_for(lambda: self.line)
                run = self.line[0]
            try:
                self.carry_out(run, database)
            except Unreachable as error:
                run.done = 0  # the database has undone them
                self.say(f"import {run.note}: database lost, starting again: {str(error).splitlines()[0]}")
                time.sleep(1)
                continue
            self.say(f"import {run.note}: all {len(run.rows)} rows added to the stock")
            with self.changed:
                self.line.pop(0)
                self.changed.notify_all()

    def carry_out(self, run: Run, database: Database) -> None:
        run.done = 0

        def steps() -> Any:
            for sku, count in run.rows:
                yield "update items set stock = stock + %s where sku = %s", (count, sku)
                run.done += 1
            yield "update imports set state = 'done' where id = %s", (run.note,)

        database.write_all(steps())

    def stop(self) -> None:
        with self.changed:
            if self.line:
                self.say(f"stopping: waiting for {len(self.line)} run(s) to finish")
            if not self.changed.wait_for(lambda: not self.line, 8):
                self.say(f"import {self.line[0].note}: not finished, all its rows are undone")


if __name__ == "__main__":
    main(Importer)
