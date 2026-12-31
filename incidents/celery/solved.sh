#!/bin/sh
# On the broker: every right refund is paid once, the withdrawn one is not, and nothing waits any more.
# On a worker: it is not stuck.
set -eu
case "$ROLE" in
    broker) /incident/state.sh | grep -qF '{"tasks_not_done": 0, "paid": [[41, 20], [42, 35], [43, 90]], "beyond_repair": null}' ;;
    *) /incident/look.py state | grep -qF '"stuck": false' ;;
esac
