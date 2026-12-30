"""Fit out the room for one problem: tables, files, services and a runbook. Root only, JSON on stdin."""

from __future__ import annotations

import json
import os
import pwd
import secrets
import subprocess
import sys
from pathlib import Path
from typing import Any

from .common import CONF, KEYS, LOGS, RUNBOOK, UNITS, WORLD, Unit
from .handbook import runbook
from .tools.svc import tell


def put(path: Path, text: str, user: str = "root", group: str = "root", mode: int = 0o644) -> None:
    path.write_text(text)
    os.chown(path, pwd.getpwnam(user).pw_uid, pwd.getpwnam(group).pw_gid)
    path.chmod(mode)


def run_sql(text: str) -> None:
    command = ["/usr/local/bin/psql", "-q", "-v", "ON_ERROR_STOP=1"]
    subprocess.run(command, input=f"set role app;\n{text}", text=True, user="postgres", check=True, cwd="/")


def main() -> None:
    plan: dict[str, Any] = json.load(sys.stdin)
    tell({"do": "status"})  # answers once the machine has finished starting
    if plan.get("sql"):
        run_sql(plan["sql"])
    for path, text in plan.get("files", {}).items():
        put(Path(path), text)
    password = secrets.token_hex(16)
    put(KEYS / "partner", password, group="app", mode=0o640)
    put(WORLD / "password", password, "world", "world", 0o600)
    units = []
    for service in plan["services"]:
        conf, noise = service.pop("conf", None), service.pop("noise", [])
        unit = Unit(**service)
        units.append(unit)
        put(UNITS / f"{unit.name}.json", json.dumps(service))
        put(LOGS / f"{unit.name}.log", "".join(f"{line}\n" for line in noise))
        if conf:
            text = "".join(f"{key} = {value}\n" for key, value in conf.items())
            put(CONF / f"{unit.name}.conf", text, "ops", "ops")
    put(RUNBOOK, runbook(units))
    for unit in units:
        code, text = tell({"do": "start", "name": unit.name, "setup": True})
        if code or "started" not in text:
            sys.exit(f"setup: {text}")
    print("set up")


if __name__ == "__main__":
    main()
