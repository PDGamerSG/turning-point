"""Stores entries in the table named in its settings. The settings are read again for every entry."""

from __future__ import annotations

from typing import Any

import psycopg2.errors
from psycopg2 import sql

from .common import read_conf
from .service import Answer, Database, Service, Unreachable, main


class Counter(Service):
    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.settings: dict[str, str] = {}
        self.last = "no entry yet"
        self.read_settings()
        self.routes = {"GET /state": self.state, "POST /entries": self.take}

    def read_settings(self) -> None:
        try:
            settings = read_conf(self.name)
        except (OSError, UnicodeDecodeError) as error:
            self.say(f"cannot read the settings: {error}")
            settings = {}
        if settings != self.settings:
            self.settings = settings
            self.say("settings: " + ", ".join(f"{key}={value}" for key, value in settings.items()))

    def says(self) -> str:
        return self.last

    def state(self, _: dict[str, Any]) -> Answer:
        return 200, {"settings": self.settings}

    def take(self, given: dict[str, Any]) -> Answer:
        ident, value = int(given["id"]), int(given["value"])
        self.read_settings()
        table = sql.Identifier(self.settings.get("table", ""))
        database = Database(self.name)
        try:
            database.write((sql.SQL("insert into {} values (%s, %s)").format(table), (ident, value)))
        except (psycopg2.Error, Unreachable) as error:
            reason = str(error).splitlines()[0]
            if isinstance(error, psycopg2.errors.UndefinedTable):
                reason = f'the setting "table" names a table that does not exist: {self.settings["table"]}'
            self.last = f"entry {ident} refused, cannot store it: {reason}"
            self.say(self.last)
            return 503, {"error": reason}
        finally:
            database.close()
        self.last = f"entry {ident} stored"
        return 202, {"accepted": ident}

    def reload(self) -> None:
        self.read_settings()
        self.say("reload: settings read")


if __name__ == "__main__":
    main(Counter)
