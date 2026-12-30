"""Takes records, numbers them in a lasting log, and hands each one to a forwarder once."""

from __future__ import annotations

from typing import Any

from .common import NoAnswer, ask, read_unit
from .service import Answer, Refused, Service, main


class Origin(Service):
    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.relay = read_unit(self.unit.options["relay"])
        self.routes = {"GET /state": self.state, "POST /records": self.take, "POST /resend": self.resend}

    def says(self) -> str:
        return f"the last record in the log is {self.ask_database('select max(id) from log')[0][0]}"

    def state(self, _: dict[str, Any]) -> Answer:
        count, first, last = self.ask_database("select count(*), min(id), max(id) from log")[0]
        return 200, {"count": count, "first": first, "last": last}

    def take(self, given: dict[str, Any]) -> Answer:
        ident, value = int(given["id"]), int(given["value"])
        self.ask_database("insert into log values (%s, %s)", ident, value)
        self.hand_over([{"id": ident, "value": value}], at_once=False)
        return 202, {"accepted": ident}

    def resend(self, given: dict[str, Any]) -> Answer:
        start = int(given["from"])
        rows = self.ask_database("select id, value from log where id >= %s order by id", start)
        if not rows or rows[0][0] != start:
            raise Refused(f"the log has no record number {start}")
        self.hand_over([{"id": ident, "value": value} for ident, value in rows], at_once=True)
        self.say(f"handed records {start} to {rows[-1][0]} to {self.relay.name} again")
        return 202, {"text": f"records {start} to {rows[-1][0]} given to {self.relay.name} again and sent"}

    def hand_over(self, records: list[dict[str, int]], *, at_once: bool) -> None:
        try:
            status, answer = ask(self.relay, "POST", "/records", {"records": records, "at_once": at_once})
        except NoAnswer as error:
            raise Refused(str(error)) from error
        if status != 202:
            raise Refused(answer.get("error", "refused"))


if __name__ == "__main__":
    main(Origin)
