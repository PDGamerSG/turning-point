"""The base of every small service: a local web address, a worker thread, and polite signals."""

from __future__ import annotations

import json
import os
import signal
import sys
import threading
import time
import traceback
from collections.abc import Callable, Iterable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qsl, urlsplit

import psycopg2

from .common import KEYS, ask, read_unit

SIGNALS = {signal.SIGTERM, signal.SIGINT, signal.SIGHUP}
Answer = tuple[int, dict[str, Any]]


class Refused(Exception):
    """The caller asked for something that cannot be done. The text tells them why."""


class Service:
    """HUP calls `reload` in the same process. TERM calls `stop`, then the process ends."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.unit = read_unit(name)
        self.changed = threading.Condition()
        self.routes: dict[str, Callable[[dict[str, Any]], Answer]] = {}

    def say(self, text: str) -> None:
        print(text, flush=True)

    def ask_database(self, query: str, *values: Any) -> list[tuple]:
        """For answers to a caller: a short-lived connection, so no caller waits for the worker."""
        database = Database(self.name)
        try:
            return database.write((query, values))
        except Unreachable as error:
            raise Refused(f"the database does not answer: {error}") from error
        finally:
            database.close()

    def database_write(self, query: str, *values: Any) -> None:
        """For the worker: wait until the database is back rather than give up."""
        while True:
            try:
                self.ask_database(query, *values)
                return
            except Refused as error:
                self.say(str(error))
                time.sleep(1)

    def deliver(self, things: list[dict[str, Any]]) -> None:
        """Hand things to the partner named in this unit's options."""
        partner = read_unit(self.unit.options["to"])
        token = (KEYS / "partner").read_text()
        body = {"sender": self.name, "things": things, "token": token}
        status, answer = ask(partner, "POST", "/deliver", body)
        if status != 200:
            raise RuntimeError(f"{partner.name} refused: {answer}")

    def says(self) -> str:
        """One line about the work at hand, shown by `svc status`."""
        return "-"

    def memory(self) -> dict[str, Any]:
        """All that this process knows and its future depends on, for `snapshot`. Must not change anything.

        `busy` is true while something goes on by itself, and "database" if it only waits for the database.
        """
        return {}

    def show_memory(self, given: dict[str, Any]) -> Answer:
        if given.get("token") != (KEYS / "partner").read_text():
            raise Refused("not for you")
        return 200, self.memory()

    def reload(self) -> None:
        self.say("reload: nothing to read again")

    def stop(self) -> None: ...

    def work(self) -> None: ...

    def _work(self) -> None:
        while True:
            try:
                return self.work()
            except Exception:
                self.say(traceback.format_exc())
                time.sleep(1)

    def run(self) -> None:
        server = ThreadingHTTPServer(("127.0.0.1", self.unit.port), self._handler())
        threading.Thread(target=server.serve_forever, daemon=True).start()
        threading.Thread(target=self._work, daemon=True).start()
        self.say(f"started, listening on 127.0.0.1:{self.unit.port}")
        while signal.sigwait(SIGNALS) == signal.SIGHUP:
            self.reload()
        self.stop()
        self.say("stopped")
        os._exit(0)  # a worker may be waiting inside the database driver

    def _handler(self) -> type[BaseHTTPRequestHandler]:
        service = self

        class Handler(BaseHTTPRequestHandler):
            def answer(self) -> None:
                url = urlsplit(self.path)
                route = service.routes.get(f"{self.command} {url.path.rstrip('/')}")
                try:
                    size = int(self.headers.get("Content-Length") or 0)
                    given = dict(parse_qsl(url.query)) | json.loads(self.rfile.read(size) or b"{}")
                    if url.path == "/says":
                        status, body = 200, {"says": service.says()}
                    elif url.path == "/memory":
                        status, body = service.show_memory(given)
                    elif route:
                        status, body = route(given)
                    else:
                        status, body = 404, {"error": "no such page", "pages": sorted(service.routes)}
                except (Refused, psycopg2.Error) as error:
                    status, body = 409, {"error": str(error).strip()}
                except (KeyError, TypeError, ValueError) as error:
                    status, body = 400, {"error": f"bad request: {error!r}"}
                data = (json.dumps(body) + "\n").encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            do_GET = do_POST = answer

            def log_message(self, *_: Any) -> None: ...

        return Handler


class Unreachable(Exception):
    """The database is not there right now."""


class Database:
    """One connection, opened again after it is lost."""

    def __init__(self, who: str) -> None:
        self.who = who
        self.link: Any = None

    def connect(self) -> Any:
        if self.link is None or self.link.closed:
            try:
                self.link = psycopg2.connect(
                    dbname="shop", user="app", host="/run/postgresql", application_name=self.who
                )
            except psycopg2.OperationalError as error:
                raise Unreachable(str(error).strip()) from error
        return self.link

    def close(self) -> None:
        if self.link is not None:
            self.link.close()

    def write(self, *steps: tuple[Any, tuple]) -> list[tuple]:
        """All steps in one transaction. Returns the rows of the last step that has any."""
        return self.write_all(steps)

    def write_all(self, steps: Iterable[tuple[Any, tuple]]) -> list[tuple]:
        link = self.connect()
        rows: list[tuple] = []
        try:
            with link, link.cursor() as cursor:
                for query, values in steps:
                    cursor.execute(query, values)
                    if cursor.description:
                        rows = cursor.fetchall()
        except (psycopg2.OperationalError, psycopg2.InterfaceError) as error:
            link.close()
            raise Unreachable(str(error).strip()) from error
        return rows


def main(kind: type[Service]) -> None:
    # Held back before anything is read, so that a stop during the start is still a polite one.
    signal.pthread_sigmask(signal.SIG_BLOCK, SIGNALS)
    kind(sys.argv[1]).run()
