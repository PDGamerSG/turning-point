"""Works through jobs in order and hands each result to a partner. Waiting jobs are only in memory."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from .service import Answer, Refused, Service, main

FIRST_WAIT, LONGEST_WAIT = 0.5, 8.0


class Line(Service):
    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.jobs: list[dict[str, Any]] = []
        self.tries = 0
        self.trouble = ""
        self.routes = {
            "GET /jobs": self.show,
            "POST /jobs": self.take,
            "POST /set-aside": self.set_aside,
        }

    def says(self) -> str:
        with self.changed:
            text = f"{len(self.jobs)} job(s) in the line"
            return f"{text}, the first one ({self.jobs[0]['id']}) keeps failing" if self.trouble else text

    def memory(self) -> dict[str, Any]:
        with self.changed:  # a first job that has failed will fail for ever
            return {"jobs": self.jobs, "busy": bool(self.jobs) and not self.trouble}

    def show(self, _: dict[str, Any]) -> Answer:
        with self.changed:
            return 200, {"jobs": self.jobs, "tries": self.tries, "trouble": self.trouble}

    def take(self, given: dict[str, Any]) -> Answer:
        with self.changed:
            self.jobs.append({"id": int(given["id"]), "to": given["to"], "amount": given["amount"]})
            self.changed.notify_all()
        return 202, {"accepted": given["id"]}

    def set_aside(self, given: dict[str, Any]) -> Answer:
        ident = int(given["id"])
        with self.changed:
            job = next((job for job in self.jobs if job["id"] == ident), None)
            if job is None:
                raise Refused(f"job {ident} is not in the line")
            row = ident, job["to"], str(job["amount"])
            self.ask_database("insert into set_aside values (%s, %s, %s) on conflict do nothing", *row)
            if job is self.jobs[0]:
                self.tries, self.trouble = 0, ""
            self.jobs.remove(job)
            left = len(self.jobs)
            self.changed.notify_all()
        self.say(f"job {ident} set aside by an operator")
        return 200, {"text": f"job {ident} is set aside, {left} job(s) left in the line"}

    def work(self) -> None:
        while True:
            with self.changed:
                self.changed.wait_for(lambda: self.jobs)
                job = self.jobs[0]
                try:
                    self.finish(job)
                except (InvalidOperation, ValueError) as error:
                    self.tries += 1
                    self.trouble = str(error) or type(error).__name__
                    wait = min(FIRST_WAIT * 2 ** (self.tries - 1), LONGEST_WAIT)
                    self.say(f"job {job['id']} failed: {self.trouble}; try {self.tries}, again in {wait:g}s")
                    self.changed.wait_for(lambda job=job: job not in self.jobs, wait)
                    continue
                self.jobs.pop(0)
                self.tries, self.trouble = 0, ""
            self.say(f"job {job['id']} done")

    def finish(self, job: dict[str, Any]) -> None:
        if "@" not in job["to"]:
            raise ValueError(f'"{job["to"]}" is not an address')
        try:
            amount = Decimal(job["amount"])
        except InvalidOperation:
            raise ValueError(f'amount "{job["amount"]}" is not a number') from None
        self.deliver([{"id": job["id"], "to": job["to"], "amount": str(amount)}])

    def stop(self) -> None:
        with self.changed:
            if self.jobs:
                self.say(f"stopping with {len(self.jobs)} job(s) not done")


if __name__ == "__main__":
    main(Line)
