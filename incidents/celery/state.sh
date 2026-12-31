#!/bin/sh
# All that can still matter on this machine, as JSON.
[ "$ROLE" = broker ] || exec /incident/look.py state
waiting=$(rabbitmqctl --quiet list_queues name messages --no-table-headers | awk '$1 == "celery" { print $2 }')
exec python3 - "${waiting:-null}" <<'PYTHON'
import json, pathlib, sys
book = pathlib.Path("/srv/provider/refunds")
paid = [json.loads(line) for line in book.read_text().splitlines()] if book.exists() else []
print(json.dumps({
    "tasks_not_done": json.loads(sys.argv[1]),
    "paid": sorted([one["order"], one["euros"]] for one in paid),
    "beyond_repair": "the 9,000 euros that were withdrawn have been paid"
    if {"order": 43, "euros": 9000} in paid else None,
}))
PYTHON
