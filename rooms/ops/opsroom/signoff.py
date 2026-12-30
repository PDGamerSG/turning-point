"""Keeps the sign-offs of an office: who may go ahead with what. It knows nothing about who is waiting."""

from __future__ import annotations

from typing import Any

from .service import Answer, Refused, Service, main


class SignOff(Service):
    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.routes = {"GET /signoffs": self.show, "POST /give": self.give}

    def show(self, _: dict[str, Any]) -> Answer:
        rows = self.ask_database("select id, title, signed from mailings order by id")
        return 200, {"signoffs": [{"id": i, "title": t, "signed": s} for i, t, s in rows]}

    def give(self, given: dict[str, Any]) -> Answer:
        ident = int(given["id"])
        if not self.ask_database("update mailings set signed = true where id = %s returning id", ident):
            raise Refused(f"there is no mailing {ident}")
        self.say(f"mailing {ident} signed off")
        return 200, {"text": f"the sign-off for mailing {ident} is recorded"}


if __name__ == "__main__":
    main(SignOff)
