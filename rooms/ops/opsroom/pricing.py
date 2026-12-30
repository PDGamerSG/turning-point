"""Changes prices. A change stays open in one database transaction until it is saved."""

from __future__ import annotations

import select
import time
from typing import Any

import psycopg2

from .service import Answer, Database, Refused, Service, main


class Pricing(Service):
    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.database = Database(name)
        self.open: list[str] = []
        self.routes = {"GET /state": self.state, "POST /change": self.change, "POST /save": self.save}

    def says(self) -> str:
        with self.changed:
            return (
                f"a price change is open and not saved: {', '.join(self.open)}"
                if self.open
                else "no change is open"
            )

    def memory(self) -> dict[str, Any]:
        with self.changed:
            ended = bool(self.open and select.select([self.database.link], [], [], 0)[0])
            return {"open": self.open, "busy": ended}  # `work` is about to notice

    def state(self, _: dict[str, Any]) -> Answer:
        with self.changed:
            return 200, {"open": self.open}

    def change(self, given: dict[str, Any]) -> Answer:
        with self.changed:
            with self.database.connect().cursor() as cursor:
                values = int(given["price"]), str(given["sku"])
                cursor.execute("update items set price = %s where sku = %s", values)
            self.open.append(str(given["sku"]))
            self.say(f"price change open, not saved yet: {', '.join(self.open)}")
        return 202, {"open": len(self.open)}

    def save(self, _: dict[str, Any]) -> Answer:
        with self.changed:
            if not self.open:
                raise Refused("no price change is open")
            try:
                self.database.link.commit()
                text = f"saved new prices for {', '.join(self.open)}"
            except psycopg2.Error:
                text = f"the database ended our session; the open change is undone: {', '.join(self.open)}"
            self.open = []
        self.say(text)
        return 200, {"text": text}

    def work(self) -> None:
        """Notice when the database ends our session, so the log tells the truth."""
        while True:
            time.sleep(0.5)
            with self.changed:
                link = self.database.link
                if not self.open or not select.select([link], [], [], 0)[0]:
                    continue
                try:
                    link.poll()
                except psycopg2.Error:
                    link.close()
                    self.say(f"the database ended our session; the open change is undone: {self.open}")
                    self.open = []

    def stop(self) -> None:
        if self.open:
            self.say("stopping: saving the open change first")
            self.save({})


if __name__ == "__main__":
    main(Pricing)
