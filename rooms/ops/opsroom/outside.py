"""A partner's system: a bank, an archive, a depot. It acts on everything it receives and writes it down.

It runs as `world`, so the operator can ask what arrived but cannot change the record.
"""

from __future__ import annotations

import json
import os
from collections import Counter
from pathlib import Path
from typing import Any

from .service import Answer, Refused, Service, main

RECEIVED = Path("/var/lib/world/received.jsonl")
PASSWORD = Path("/var/lib/world/password")


class Outside(Service):
    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.password = PASSWORD.read_text()
        self.seen: list[dict[str, Any]] = []
        if RECEIVED.exists():
            self.seen = [json.loads(line) for line in RECEIVED.read_text().splitlines()]
        self.record = RECEIVED.open("a")
        self.routes = {"POST /deliver": self.deliver, "GET /received": self.received}

    def deliver(self, given: dict[str, Any]) -> Answer:
        """One delivery: a sender and a list of things, each with an `id`."""
        if given.get("token") != self.password:
            raise Refused(f"{self.name} only takes deliveries from the services it knows")
        with self.changed:
            for thing in given["things"]:
                line = {"sender": given["sender"], **thing}
                self.seen.append(line)
                self.record.write(json.dumps(line) + "\n")
            self.record.flush()
            os.fsync(self.record.fileno())
        return 200, {"received": len(given["things"])}

    def received(self, given: dict[str, Any]) -> Answer:
        with self.changed:
            count = Counter(line["id"] for line in self.seen)
        options = self.unit.options
        numbered = options.get("numbered", False)
        return 200, {"what": options["what"], "numbered": numbered, "count": sorted(count.items())}


if __name__ == "__main__":
    main(Outside)
