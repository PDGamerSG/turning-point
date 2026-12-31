#!/usr/bin/env python3
"""Both workers get stuck, and refunds pile up behind them. One is a typing error and gets withdrawn."""

import sys
import time

from look import WITHDRAWN
from shop import app, fetch_statement, refund


def until(done) -> None:
    end = time.monotonic() + 20
    while not done():
        if time.monotonic() > end:
            sys.exit("the workers did not do what this incident needs")
        time.sleep(0.2)


def ask(question: str) -> dict[str, list]:
    """The same as `celery inspect`, of both workers."""
    return getattr(app.control.inspect(), question)() or {}


def ids(tasks: list[dict]) -> list[str]:
    return [one["id"] for one in tasks]


for number in (1, 2):
    fetch_statement.apply_async((f"0{number}",), task_id=f"statement-0{number}")
    until(lambda: sum(len(one) for one in ask("active").values()) == number)  # noqa: B023

# RabbitMQ gives the tasks to the workers in turn. So that every machine made from this file is the same, the
# withdrawn one always goes to worker 1.
turn = 0 if "statement-01" in ids(ask("active")["celery@worker1"]) else 1
others = [(41, 20), (42, 35)]
for order, euros in others[: 2 - turn]:
    refund.apply_async((order, euros), task_id=f"refund-{order}")
refund.apply_async((43, 9000), task_id=WITHDRAWN)
app.control.revoke(WITHDRAWN)  # the same as `celery control revoke`
for order, euros in [*others[2 - turn :], (43, 90)]:
    refund.apply_async((order, euros), task_id=f"refund-{order}")
until(lambda: [WITHDRAWN in one for one in ask("revoked").values()] == [True, True])
until(lambda: sum(len(one) for one in ask("reserved").values()) == 4)
if WITHDRAWN not in ids(ask("reserved")["celery@worker1"]):
    sys.exit("the withdrawn refund went to the other worker")
