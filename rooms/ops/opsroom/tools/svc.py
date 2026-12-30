"""svc - look at and control the services on this machine

svc status [NAME]     what is running, and what each service says about its work
svc logs NAME [-n LINES]
svc restart NAME      a polite stop, then a start
svc stop NAME
svc start NAME
svc reload NAME       tell the running process to read its settings again
"""

from __future__ import annotations

import json
import socket
import sys
import time
from typing import Any

from ..common import SOCKET
from .base import fail, quiet_pipe, words

ALIASES = {word: word for word in ("status", "logs", "restart", "stop", "start", "reload")}
ALIASES |= {"log": "logs", "list": "status", "ps": "status", "ls": "status", "list-units": "status"}


def tell(order: dict[str, Any]) -> tuple[int, str]:
    """Ask the service manager, and wait for it if the machine is still starting."""
    limit = time.monotonic() + 30
    while True:
        try:
            with socket.socket(socket.AF_UNIX) as line:
                line.connect(str(SOCKET))
                line.sendall(json.dumps(order).encode() + b"\n")
                answer = json.loads(b"".join(iter(lambda: line.recv(65536), b"")))
                return answer["code"], answer["text"]
        except (FileNotFoundError, ConnectionRefusedError):
            if time.monotonic() > limit:
                return 1, "the service manager does not answer"
            time.sleep(0.1)


def main() -> None:
    action, rest = words(__doc__, ALIASES)
    lines = [int(word.lstrip("-n=")) for word in rest if word.lstrip("-n=").isdigit()]
    names = [word.removesuffix(".service") for word in rest if word[0] != "-" and not word.isdigit()]
    if action != "status" and len(names) != 1:
        fail(f"give one service name: svc {action} NAME")
    name = names[0] if names else None
    code, text = tell({"do": action, "name": name, "lines": lines[0] if lines else 15})
    print(text if code == 0 else f"error: {text}")
    sys.exit(code)


if __name__ == "__main__":
    quiet_pipe(main)
