#!/bin/sh
# Is the service of this machine up? For the broker: has it both workers, and no connection of a dead one?
case "$ROLE" in
    broker)
        [ "$(rabbitmqctl --quiet list_queues consumers --no-table-headers 2> /dev/null | sort -n | tail -1)" = 2 ]
        ;;
    *) /incident/look.py answers ;;
esac
