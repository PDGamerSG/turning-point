#!/usr/bin/env python3
"""The shop's checkout. It keeps an open connection for the orders, as a pool does, and a circuit breaker.

    shop.py start | restart | running | state | solved | work

Orders wait in a folder until the shop is open. Twice a second a probe opens a new connection to whichever
server takes writes (`target_session_attrs=read-write`, a standard option of PostgreSQL's client). If that
works, the shop opens and the waiting orders are sent, over the open connection if there is one. An order is
confirmed to the customer when the database has said that it is committed.
"""

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import psycopg2

DATABASE = "host=primary,standby dbname=shop target_session_attrs=read-write connect_timeout=2 user="
QUEUE, TAKEN, PID = Path("/srv/shop/queue"), Path("/srv/shop/taken"), Path("/run/shop.pid")
NOW = Path("/run/shop.json")
"""What the running checkout says about itself. It is gone after a power cut."""


def connect(user: str = "shop"):
    return psycopg2.connect(DATABASE + user)


def is_open() -> bool:
    try:
        connect().close()
        return True
    except psycopg2.Error:
        return False


def keep(path: Path, text: str) -> None:
    """Written, and on the disk, before anybody is told."""
    with path.open("w") as file:
        file.write(text)
        file.flush()
        os.fsync(file.fileno())
    folder = os.open(path.parent, os.O_RDONLY)
    os.fsync(folder)
    os.close(folder)


def work() -> None:
    PID.write_text(str(os.getpid()))
    held = None
    while True:
        opened = is_open()
        for order in sorted(QUEUE.iterdir()) if opened else ():
            try:
                held = held or connect()
                with held, held.cursor() as cursor:
                    cursor.execute(
                        "insert into orders (id, customer) values (%s, %s) on conflict do nothing",
                        (int(order.name), order.read_text()),
                    )
            except psycopg2.Error:
                # The connection is no use any more. The order stays, and the next round tries again.
                held = None
                break
            keep(TAKEN / order.name, "confirmed")
            order.unlink()
        if held is None and opened:
            held = connect()
        server = held and held.info.host
        if held:
            try:  # a pool looks after its connection, and drops one that has died
                with held, held.cursor() as cursor:
                    cursor.execute("select 1")
            except psycopg2.Error:
                held, server = None, None
        shown = NOW.with_suffix(".new")
        shown.write_text(json.dumps({"open": opened, "connected_to": server}))
        shown.rename(NOW)
        time.sleep(0.5)


def running() -> int | None:
    try:
        pid = int(PID.read_text())
        os.kill(pid, 0)
        return pid
    except (OSError, ValueError):
        return None


def start() -> None:
    NOW.unlink(missing_ok=True)
    with open("/tmp/shop.log", "a") as log:
        subprocess.Popen(
            [__file__, "work"],
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )


def stop() -> None:
    if pid := running():
        os.kill(pid, signal.SIGKILL)
        while running():
            time.sleep(0.05)


def confirmed_but_gone() -> int:
    """Orders the customer was told are placed, and that the server which takes orders now does not have."""
    told = {int(one.name) for one in TAKEN.iterdir()}
    try:
        with connect() as database, database.cursor() as cursor:
            cursor.execute("select id from orders")
            return len(told - {id for (id,) in cursor})
    except psycopg2.Error:
        return 0  # no server takes orders now, so nobody can say


def state() -> dict:
    now = json.loads(NOW.read_text()) if running() and NOW.exists() else {"open": None, "connected_to": None}
    gone = confirmed_but_gone()
    return now | {
        "waiting": len(list(QUEUE.iterdir())),
        "confirmed": len(list(TAKEN.iterdir())),
        "confirmed_but_gone": gone,
        "beyond_repair": f"{gone} confirmed orders are not on the server that takes orders now"
        if gone
        else None,
    }


def solved() -> bool:
    """Every waiting order is placed, none that was confirmed is missing, and the next customer can order."""
    (QUEUE / "900").write_text("the next customer")
    limit = time.monotonic() + 10
    while list(QUEUE.iterdir()) and time.monotonic() < limit:
        time.sleep(0.2)
    try:
        with connect() as database, database.cursor() as cursor:
            cursor.execute("select count(*) from orders where id in (41, 42, 43, 900)")
            return cursor.fetchone() == (4,) and not list(QUEUE.iterdir()) and not confirmed_but_gone()
    except psycopg2.Error:
        return False


if __name__ == "__main__":
    match sys.argv[1]:
        case "work":
            work()
        case "start":
            start()
        case "restart":
            stop()
            start()
        case "running":
            sys.exit(not (running() and NOW.exists()))
        case "state":
            print(json.dumps(state()))
        case "solved":
            sys.exit(not solved())
