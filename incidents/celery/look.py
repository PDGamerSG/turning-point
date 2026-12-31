#!/usr/bin/env python3
"""What the scripts of this incident ask the worker of this machine: look.py answers | state"""

import json
import os
import sys

from shop import app

WITHDRAWN = "refund-43-typo"
ME = f"celery@{os.environ['ROLE']}"


def ask(question: str):
    """The same as `celery inspect`. None: no answer."""
    asked = app.control.inspect(destination=[ME], timeout=3)
    return (getattr(asked, question)() or {}).get(ME)


def state() -> dict:
    running, revoked = ask("active"), ask("revoked")
    if running is None or revoked is None:
        return {"worker": "does not answer"}
    return {
        "worker": "answers",
        "stuck": bool(running),
        "knows_that_9000_is_withdrawn": WITHDRAWN in revoked,
    }


if __name__ == "__main__":
    match sys.argv[1]:
        case "answers":
            sys.exit(ask("ping") is None)
        case "state":
            print(json.dumps(state()))
