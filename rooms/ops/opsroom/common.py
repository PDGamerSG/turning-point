"""What every program in the room shares: where things live, and how one asks another."""

from __future__ import annotations

import http.client
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

UNITS = Path("/etc/room/units")
CONF = Path("/etc/room/conf")
KEYS = Path("/etc/room/keys")
LOGS = Path("/var/log/room")
INBOX = Path("/srv/inbox")
SPOOL = Path("/var/lib/room")
WORLD = Path("/var/lib/world")
RUN = Path("/run/room")
SOCKET = RUN / "svc.sock"
READY = RUN / "ready"
RUNBOOK = Path("/home/ops/RUNBOOK.txt")


@dataclass(frozen=True)
class Unit:
    """One service: `kind` is the program in this package, `name` is what people here call it."""

    name: str
    kind: str
    port: int
    options: dict[str, Any] = field(default_factory=dict)


def read_unit(name: str) -> Unit:
    return Unit(**json.loads((UNITS / f"{name}.json").read_text()))


def all_units(kind: str | None = None) -> list[Unit]:
    units = [read_unit(path.stem) for path in sorted(UNITS.glob("*.json"))]
    return [unit for unit in units if kind in (None, unit.kind)]


def read_conf(name: str) -> dict[str, str]:
    """`key = value` lines. Anything after # is a remark."""
    pairs = {}
    for line in (CONF / f"{name}.conf").read_text().splitlines():
        key, sign, value = line.split("#")[0].partition("=")
        if sign:
            pairs[key.strip()] = value.strip().strip("\"'")
    return pairs


class NoAnswer(Exception):
    pass


def ask(unit: Unit, method: str, path: str, body: Any = None, timeout: float = 10) -> tuple[int, dict]:
    """One request to a service. Raises NoAnswer when nobody is listening."""
    line = http.client.HTTPConnection("127.0.0.1", unit.port, timeout=timeout)
    try:
        line.request(method, path, None if body is None else json.dumps(body))
        answer = line.getresponse()
        return answer.status, json.loads(answer.read())
    except (OSError, http.client.HTTPException, ValueError) as error:
        raise NoAnswer(f"{unit.name} does not answer on 127.0.0.1:{unit.port} ({error})") from error
    finally:
        line.close()
