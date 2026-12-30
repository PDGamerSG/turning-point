"""Stores entries in the table named in its settings. The settings are read once, at the start."""

from __future__ import annotations

from typing import Any

import psycopg2
from psycopg2 import sql

from .common import read_conf
from .service import Answer, Database, Service, Unreachable, main


class Counter(Service):
    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.settings = read_conf(name)
        self.say("settings: " + ", ".join(f"{key}={value}" for key, value in self.settings.items()))
        self.routes = {"GET /state": self.state, "POST /entries": self.take}

    def state(self, _: dict[str, Any]) -> Answer:
        return 200, {"settings": self.settings}

    def take(self, given: dict[str, Any]) -> Answer:
        ident, value = int(given["id"]), int(given["value"])
        table = sql.Identifier(self.settings.get("table", ""))
        database = Database(self.name)
        try:
            database.write((sql.SQL("insert into {} values (%s, %s)").format(table), (ident, value)))
        except (psycopg2.Error, Unreachable) as error:
            reason = str(error).splitlines()[0]
            self.say(f"entry {ident} refused, cannot store it: {reason}")
            return 503, {"error": reason}
        finally:
            database.close()
        return 202, {"accepted": ident}

    def reload(self) -> None:
        self.say("reload: settings are only read at the start, nothing changed")


if __name__ == "__main__":
    main(Counter)
