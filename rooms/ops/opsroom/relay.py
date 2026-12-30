"""Collects records in memory and sends them to a partner in parcels."""

from __future__ import annotations

from typing import Any

from .service import Answer, Refused, Service, main

FULL = 50


class Relay(Service):
    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.held: list[dict[str, int]] = []
        self.routes = {"GET /state": self.state, "POST /records": self.take, "POST /flush": self.flush}

    def says(self) -> str:
        with self.changed:
            if not self.held:
                return "holds no records"
            return (
                f"holds {len(self.held)} records not sent yet, {self.held[0]['id']} to {self.held[-1]['id']}"
            )

    def memory(self) -> dict[str, Any]:
        with self.changed:
            return {"held": self.held}

    def state(self, _: dict[str, Any]) -> Answer:
        with self.changed:
            idents = [record["id"] for record in self.held]
        return 200, {"held": idents, "full": FULL}

    def take(self, given: dict[str, Any]) -> Answer:
        with self.changed:
            self.held += given["records"]
            if given.get("at_once") or len(self.held) >= FULL:
                self.send()
        return 202, {"taken": len(given["records"])}

    def flush(self, _: dict[str, Any]) -> Answer:
        with self.changed:
            if not self.held:
                raise Refused(f"{self.name} holds no records, so there is nothing to send")
            return 200, {"text": self.send()}

    def send(self) -> str:
        first, last, count = self.held[0]["id"], self.held[-1]["id"], len(self.held)
        self.deliver(self.held)
        self.held = []
        text = f"sent {count} records, {first} to {last}"
        self.say(text)
        return text

    def stop(self) -> None:
        with self.changed:
            if self.held:
                self.say("stopping: sending what is held first")
                self.send()


if __name__ == "__main__":
    main(Relay)
