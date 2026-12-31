#!/bin/sh
# worker.sh start|restart: one Celery worker on this machine. A machine without a worker has nothing to do.
set -eu
case "$ROLE" in worker1 | worker2) ;; *) exit 0 ;; esac
PID=/run/worker.pid

alive() { [ -e "$PID" ] && pgrep -s "$(cat "$PID")" > /dev/null; }

start() {
    # In a session of its own, whose number is that of the worker.
    setsid celery --app shop worker --hostname "celery@$ROLE" --concurrency 1 --loglevel INFO --pidfile "$PID" \
        >> /tmp/worker.log 2>&1 < /dev/null &
}

# Ask, wait 10 seconds, then kill the worker and its children, as `docker stop` does.
stop() {
    alive || return 0
    kill -TERM "$(cat "$PID")"
    for _ in $(seq 100); do
        alive || return 0
        sleep 0.1
    done
    pkill -KILL -s "$(cat "$PID")"
    while alive; do sleep 0.1; done
    rm -f "$PID"
}

case "$1" in
    start) start ;;
    restart)
        stop
        start
        until /incident/look.py answers; do sleep 0.2; done
        ;;
esac
