"""Prepares mailings and sends each one to a partner as soon as it is signed off.

A crew is one preparation of one mailing. Crews are kept in memory. A polite stop writes them down, and the
next start takes them up again; after a crash there is nothing written down.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from typing import Any

from .common import SPOOL
from .service import Answer, Refused, Service, main

LOOK_EVERY = 0.3


@dataclass
class Crew:
    mailing: int
    copies: int


class Mailroom(Service):
    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.crews: list[Crew] = []
        self.parked = SPOOL / f"{name}.json"
        self.take_up()
        self.routes = {"GET /mailings": self.show, "POST /launch": self.launch}

    def says(self) -> str:
        with self.changed:
            crews = [f"a crew for mailing {crew.mailing} is alive and waits" for crew in self.crews]
        return "; ".join(crews) or "no crew is alive"

    def memory(self) -> dict[str, Any]:
        with self.changed:
            return {"crews": [asdict(crew) for crew in self.crews]}

    def show(self, _: dict[str, Any]) -> Answer:
        with self.changed:
            rows = self.ask_database("select id, title, signed, sent from mailings order by id")
            standing = [crew.mailing for crew in self.crews]
        listed = [
            {"id": i, "title": t, "signed": signed, "sent": sent, "crews": standing.count(i)}
            for i, t, signed, sent in rows
        ]
        return 200, {"mailings": listed}

    def launch(self, given: dict[str, Any]) -> Answer:
        ident = int(given["id"])
        found = self.ask_database("select copies from mailings where id = %s", ident)
        if not found:
            raise Refused(f"there is no mailing {ident}")
        with self.changed:
            self.crews.append(Crew(ident, found[0][0]))
            count = sum(crew.mailing == ident for crew in self.crews)
        self.say(f"mailing {ident}: a new crew has prepared {found[0][0]} copies and waits for the sign-off")
        return 202, {"text": f"mailing {ident}: new crew at work, {count} standing by now"}

    def work(self) -> None:
        while True:
            with self.changed:
                if self.crews:
                    try:
                        self.send_signed()
                    except Refused as error:
                        self.say(str(error))
            time.sleep(LOOK_EVERY)

    def send_signed(self) -> None:
        signed = {ident for (ident,) in self.ask_database("select id from mailings where signed")}
        for crew in [crew for crew in self.crews if crew.mailing in signed]:
            self.deliver([{"id": crew.mailing, "copies": crew.copies}])
            self.crews.remove(crew)
            self.ask_database("update mailings set sent = true where id = %s", crew.mailing)
            self.say(f"mailing {crew.mailing}: {crew.copies} copies sent")

    def take_up(self) -> None:
        if self.parked.exists():
            self.crews = [Crew(**crew) for crew in json.loads(self.parked.read_text())]
            self.parked.unlink()
            for crew in self.crews:
                self.say(f"mailing {crew.mailing}: crew taken up again, waits for the sign-off")

    def stop(self) -> None:
        with self.changed:
            if self.crews:
                self.parked.write_text(json.dumps([asdict(crew) for crew in self.crews]))
                self.say(f"stopping: {len(self.crews)} crew(s) written down for the next start")


if __name__ == "__main__":
    main(Mailroom)
