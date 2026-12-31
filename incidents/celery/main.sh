#!/bin/sh
# One image for three machines. A machine stops when its first program ends, and an operator may restart the
# service, so this program is not the service itself.
case "$ROLE" in
    broker) /incident/broker.sh ;;
    worker1 | worker2) /incident/worker.sh start ;;
    *) echo "ROLE is broker, worker1 or worker2, not '$ROLE'" >&2; exit 1 ;;
esac
while :; do
    sleep 3600 &
    wait $!
done
