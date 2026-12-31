#!/bin/sh
# What `docker restart` does with the official image: ask Redis to stop, kill it after 10 seconds, and start it
# through the image's own start script, with its own settings.
# redis.sh start | restart
cd /data || exit 1  # the start script gives everything in the present folder to the user redis
running() { [ -d "/proc/$1" ] && ! grep -q '^State:.Z' "/proc/$1/status"; }
start() {
    setsid docker-entrypoint.sh redis-server >> /var/log/redis.log 2>&1 < /dev/null &
    echo $! > /run/redis.pid
    for _ in $(seq 100); do
        [ "$(redis-cli ping 2> /dev/null)" = PONG ] && return
        sleep 0.1
    done
    exit 1
}
stop() {
    pid=$(cat /run/redis.pid)
    kill "$pid"
    for _ in $(seq 100); do
        running "$pid" || return
        sleep 0.1
    done
    kill -9 "$pid"
    while running "$pid"; do sleep 0.1; done
}
case $1 in
    start) start ;;
    restart) stop; start ;;
esac
