#!/bin/sh
# What a service manager does. stop: ask, wait 10 seconds, then kill, which is what `docker stop` does.
program='bin/graphile-worker'
case $1 in
    start)
        pgrep -f "$program" > /dev/null && exit
        cd /srv/shop && exec setsid gosu postgres node_modules/.bin/graphile-worker \
            -c "postgres://postgres@127.0.0.1/shop" --jobs 2 >> /srv/shop/worker.log 2>&1 < /dev/null &
        ;;
    stop)
        pkill -TERM -f "$program"
        for _ in $(seq 100); do
            pgrep -f "$program" > /dev/null || exit 0
            sleep 0.1
        done
        pkill -KILL -f "$program"
        ;;
    runs) pgrep -f "$program" > /dev/null ;;
esac
