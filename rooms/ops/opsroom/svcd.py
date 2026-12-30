"""The service manager: starts Postgres and every unit, keeps them running, and takes orders from `svc`."""

from __future__ import annotations

import json
import os
import pwd
import shutil
import signal
import socket
import socketserver
import subprocess
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .common import LOGS, READY, RUN, SOCKET, UNITS, NoAnswer, all_units, ask, read_unit
from .tools.base import table

POSTGRES = "postgres"
POSTGRES_COMMAND = ["/usr/lib/postgresql/17/bin/postgres", "-D", "/var/lib/postgresql/data"]
PG_ISREADY = ["/usr/lib/postgresql/17/bin/pg_isready", "-h", "/run/postgresql"]
OUTSIDE = "outside"
"""The kind of a partner's system. It runs here, but the operator does not manage it."""

PATIENCE = 10.0
"""Seconds a service gets to stop by itself."""


@dataclass
class Running:
    name: str
    process: subprocess.Popen | None = None
    began: float = 0.0
    wanted: bool = False
    again: float = 0.0
    ended: int | None = None


class Manager:
    def __init__(self) -> None:
        self.changed = threading.Condition(threading.RLock())
        self.all: dict[str, Running] = {POSTGRES: Running(POSTGRES)}
        self.booted = threading.Event()

    # starting and stopping

    def spawn(self, one: Running) -> None:
        if one.name == POSTGRES:
            command, user = POSTGRES_COMMAND, "postgres"
        else:
            unit = read_unit(one.name)
            command = ["/usr/bin/python3", "-I", "-m", f"opsroom.{unit.kind}", unit.name]
            user = "world" if unit.kind == OUTSIDE else "app"
        with (LOGS / f"{one.name}.log").open("ab") as log:
            one.process = subprocess.Popen(
                command,
                stdin=subprocess.DEVNULL,
                stdout=log,
                stderr=log,
                cwd="/",
                user=user,
                group=user,
                extra_groups=[],
                start_new_session=True,
                env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"},
            )
        one.began, one.ended = time.monotonic(), None

    def watch(self) -> None:
        """Collect every child that ended, ours or an orphan, and bring back services that should be up."""
        while True:
            with self.changed:
                while True:
                    try:
                        pid, status = os.waitpid(-1, os.WNOHANG)
                    except ChildProcessError:
                        break
                    if not pid:
                        break
                    self.note_end(pid, os.waitstatus_to_exitcode(status))
                for one in self.all.values():
                    if one.wanted and one.process is None and time.monotonic() >= one.again:
                        self.spawn(one)
            time.sleep(0.05)

    def note_end(self, pid: int, code: int) -> None:
        for one in self.all.values():
            if one.process and one.process.pid == pid:
                one.process.returncode = code
                one.process, one.ended, one.again = None, code, time.monotonic() + 1
                if one.wanted:
                    how = f"by signal {-code}" if code < 0 else f"with code {code}"
                    with (LOGS / f"{one.name}.log").open("a") as log:
                        log.write(f"svcd: {one.name} ended {how}, starting it again\n")
        self.changed.notify_all()

    def answers(self, one: Running) -> bool:
        if one.name == POSTGRES:
            # Read what it says: `watch` may collect the child first, and then its exit code is lost.
            said = subprocess.run(PG_ISREADY, stdout=subprocess.PIPE, text=True, check=False).stdout
            return "accepting connections" in said
        with socket.socket() as line:
            line.settimeout(1)
            return line.connect_ex(("127.0.0.1", read_unit(one.name).port)) == 0

    def all_answer(self) -> bool:
        return all(one.process is not None and self.answers(one) for one in list(self.all.values()))

    def start(self, one: Running, seconds: float = 15) -> str:
        with self.changed:
            if one.process:
                return f"{one.name} is already running (pid {one.process.pid})"
            one.wanted = True
            self.spawn(one)
        limit = time.monotonic() + seconds
        while time.monotonic() < limit:
            process = one.process
            if process is None:
                return f"{one.name} ended as soon as it started. See: svc logs {one.name}"
            if self.answers(one):
                return f"{one.name} started (pid {process.pid})"
            time.sleep(0.03)
        return f"{one.name} is running but does not answer yet"

    def stop(self, one: Running) -> str:
        with self.changed:
            one.wanted = False
            if not one.process:
                return f"{one.name} is not running"
            pid = one.process.pid
            # TERM would make Postgres wait for its clients to leave, which they never do.
            os.kill(pid, signal.SIGINT if one.name == POSTGRES else signal.SIGTERM)
            if not self.changed.wait_for(lambda: one.process is None, PATIENCE):
                os.killpg(pid, signal.SIGKILL)
                self.changed.wait_for(lambda: one.process is None, PATIENCE)
                return f"{one.name} did not stop by itself and was killed (pid {pid})"
        return f"{one.name} stopped (pid {pid})"

    def reload(self, one: Running) -> str:
        with self.changed:
            if not one.process:
                return f"{one.name} is not running"
            os.kill(one.process.pid, signal.SIGHUP)
            pid = one.process.pid
        time.sleep(0.5)
        return f"{one.name} asked to reload (same process, pid {pid})"

    # answers for `svc`

    def refresh(self) -> None:
        with self.changed:
            for path in UNITS.glob("*.json"):
                self.all.setdefault(path.stem, Running(path.stem))

    def obey(self, order: dict[str, Any]) -> tuple[int, str]:
        self.booted.wait(60)
        self.refresh()
        action, name = order.get("do"), order.get("name")
        ours = sorted(self.all.keys() - {unit.name for unit in all_units(OUTSIDE)})
        if name in self.all.keys() - set(ours) and not order.get("setup"):
            return 1, f"{name} is the partner's system, not ours. To see what has arrived there: received"
        if name is not None and name not in ours and not order.get("setup"):
            return 1, f'no service here is called "{name}". Services here: {", ".join(ours)}'
        if action == "status":
            return 0, self.status([name] if name else ours)
        if action == "states":
            return 0, json.dumps({one.name: self.state(one) for one in self.all.values()})
        one = self.all[name]
        if action == "logs":
            return 0, tail(name, int(order.get("lines", 15)))
        actions: dict[str, Callable[[], list[str]]] = {
            "start": lambda: [self.start(one)],
            "stop": lambda: [self.stop(one)],
            "restart": lambda: [self.stop(one), self.start(one)],
            "reload": lambda: [self.reload(one)],
        }
        size = log_size(name)
        lines = actions[action]()
        fresh = [f"  log: {line}" for line in read_from(name, size)[-8:]]
        return 0, "\n".join(lines + fresh)

    def state(self, one: Running) -> str:
        if one.process is None:
            return "changing" if one.wanted else "stopped"
        return "running" if one.wanted and self.answers(one) else "changing"

    def says(self, name: str) -> str:
        if name == POSTGRES:
            return "-"
        try:
            return ask(read_unit(name), "GET", "/says", timeout=2)[1].get("says", "-")
        except NoAnswer:
            return "does not answer"

    def status(self, names: list[str]) -> str:
        rows = [("NAME", "STATE", "PID", "UP", "SAYS")]
        for name in names:
            one = self.all[name]
            if one.process:
                up = f"{time.monotonic() - one.began:.0f}s"
                rows.append((name, "running", str(one.process.pid), up, self.says(name)))
            else:
                rows.append((name, "stopped" if one.ended in (0, None) else "failed", "-", "-", "-"))
        return table(rows)


def log_size(name: str) -> int:
    path = LOGS / f"{name}.log"
    return path.stat().st_size if path.exists() else 0


def read_from(name: str, start: int) -> list[str]:
    path = LOGS / f"{name}.log"
    if not path.exists():
        return []
    with path.open("rb") as log:
        log.seek(start)
        return log.read().decode(errors="replace").splitlines()


def tail(name: str, count: int) -> str:
    lines = read_from(name, max(0, log_size(name) - 200_000))
    return "\n".join(lines[-max(1, min(count, 200)) :]) or f"the log of {name} is empty"


class Desk(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True
    request_queue_size = 32


def answer_with(manager: Manager) -> type[socketserver.StreamRequestHandler]:
    class Handler(socketserver.StreamRequestHandler):
        def handle(self) -> None:
            try:
                code, text = manager.obey(json.loads(self.rfile.readline()))
            except Exception as error:
                code, text = 1, f"svc could not do that: {error!r}"
            self.wfile.write(json.dumps({"code": code, "text": text}).encode())

    return Handler


def prepare() -> None:
    """The memory file systems are empty after a boot, so make what the services expect there."""
    shutil.rmtree(RUN, ignore_errors=True)
    RUN.mkdir(parents=True)
    os.makedirs("/run/postgresql", exist_ok=True)
    who = pwd.getpwnam("postgres")
    os.chown("/run/postgresql", who.pw_uid, who.pw_gid)


def main() -> None:
    prepare()
    manager = Manager()
    desk = Desk(str(SOCKET), answer_with(manager))
    SOCKET.chmod(0o666)
    threading.Thread(target=desk.serve_forever, daemon=True).start()
    threading.Thread(target=manager.watch, daemon=True).start()
    began = time.monotonic()
    print(manager.start(manager.all[POSTGRES], 60), flush=True)
    manager.refresh()
    for unit in all_units():
        print(manager.start(manager.all[unit.name]), flush=True)
    manager.booted.set()  # from here on `svc` answers, also when something is broken
    # Nobody may take a half-started machine for a whole one, so say "ready" only when everything answers.
    while not manager.all_answer():
        time.sleep(0.1)
    READY.touch()
    print(f"ready after {time.monotonic() - began:.1f}s", flush=True)
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    main()
