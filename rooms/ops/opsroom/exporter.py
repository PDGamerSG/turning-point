"""Builds one file per request, row by row, and sends it to a partner when the last row is in.

The request is a row in Postgres. The run (which rows are done, the file so far) is only in this process.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from .service import Answer, Database, Refused, Service, main

ROW_SECONDS = 0.0004


@dataclass
class Run:
    request: int
    rows: list[tuple[int, int]]
    pause_at: int | None = None
    done: int = 0
    cents: int = 0
    paused: bool = field(default=False)
    sent: bool = field(default=False)

    def __str__(self) -> str:
        where = f"at row {self.done} of {len(self.rows)}"
        return f"alive, paused {where}" if self.paused else f"alive, waiting its turn {where}"


class Exporter(Service):
    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.database = Database(name)
        self.line: list[Run] = []
        self.routes = {
            "GET /requests": self.requests,
            "POST /submit": self.submit,
            "POST /resume": self.resume,
        }

    def says(self) -> str:
        with self.changed:
            return "; ".join(f"run of {run.request} is {run}" for run in self.line) or "no run is alive"

    def memory(self) -> dict[str, Any]:
        with self.changed:
            line = [
                {
                    "request": run.request,
                    "row": run.done,
                    "paused": run.paused,
                    "sent": run.sent,
                    "stop_at": run.pause_at,
                }
                for run in self.line
            ]
            head = self.line[0] if self.line else None
        busy: bool | str = head is not None and not head.paused
        if head and head.sent:  # the file is gone, only the note in the database is missing
            busy = "database"
        return {"line": line, "busy": busy}

    def requests(self, _: dict[str, Any]) -> Answer:
        rows = self.ask_database("select id, title, state from requests order by id")
        with self.changed:
            runs: dict[int, list[str]] = {}
            for run in self.line:
                runs.setdefault(run.request, []).append(str(run))
        listed = [{"id": i, "title": t, "recorded": s, "runs": runs.get(i, [])} for i, t, s in rows]
        return 200, {"requests": listed}

    def submit(self, given: dict[str, Any]) -> Answer:
        request = int(given["id"])
        rows = self.ask_database("select n, cents from request_rows where request = %s order by n", request)
        if not rows:
            raise Refused(f"there is no request {request}")
        pause_at = int(given["pause_at"]) if "pause_at" in given else None
        with self.changed:
            self.line.append(Run(request, rows, pause_at))
            place = len(self.line)
            for run in self.line:
                run.paused = False
            self.changed.notify_all()
        self.database_write("update requests set state = 'running' where id = %s", request)
        self.say(f"request {request}: new run from row 1, number {place} in line")
        return 202, {"text": f"new run of {request} is number {place} in line, starting from row 1"}

    def resume(self, given: dict[str, Any]) -> Answer:
        request = int(given["id"])
        with self.changed:
            run = next((run for run in self.line if run.request == request), None)
            if run is None:
                raise Refused(f"this worker has no run of {request} in memory, so there is nothing to resume")
            if not run.paused:
                raise Refused(f"the run of {request} is not paused")
            run.paused = False
            self.changed.notify_all()
        self.say(f"request {request}: resumed at row {run.done}")
        return 202, {"text": f"run of {request} goes on from row {run.done} of {len(run.rows)}"}

    def work(self) -> None:
        while True:
            with self.changed:
                self.changed.wait_for(lambda: self.line and not self.line[0].paused)
                run = self.line[0]
            self.build(run)
            if run.paused:
                self.say(f"request {run.request}: paused at row {run.done} of {len(run.rows)} by an operator")
                continue
            file = {"id": run.request, "rows": run.done, "cents": run.cents}
            self.deliver([file])
            run.sent = True
            self.say(f"request {run.request}: file with {run.done} rows sent")
            self.database_write("update requests set state = 'sent' where id = %s", run.request)
            with self.changed:
                self.line.pop(0)
                self.changed.notify_all()

    def build(self, run: Run) -> None:
        for _, cents in run.rows[run.done :]:
            if run.done == run.pause_at:
                run.pause_at, run.paused = None, True
                return
            run.cents += cents
            run.done += 1
            time.sleep(ROW_SECONDS)

    def stop(self) -> None:
        with self.changed:
            if self.line:
                self.say(f"stopping: finishing {len(self.line)} run(s) first")
            for run in self.line:
                run.pause_at, run.paused = None, False
            self.changed.notify_all()
            self.changed.wait_for(lambda: not self.line, 8)


if __name__ == "__main__":
    main(Exporter)
