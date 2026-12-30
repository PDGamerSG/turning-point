#!/bin/sh
# What a service manager does. Every setting but the data directory and the quota is etcd's default.
# etcd.sh start | stop | restart | empty (start with a new, empty data directory)
data=/var/lib/etcd
start() {
    setsid etcd --data-dir "$data" --quota-backend-bytes=$((16 * 1024 * 1024)) >> /var/log/etcd.log 2>&1 < /dev/null &
    echo $! > /run/etcd.pid
    for _ in $(seq 100); do
        etcdctl endpoint status > /dev/null 2>&1 && return
        sleep 0.1
    done
    exit 1
}
stop() {
    pid=$(cat /run/etcd.pid)
    kill "$pid"
    while [ -d "/proc/$pid" ] && ! grep -q '^State:.Z' "/proc/$pid/status"; do sleep 0.1; done
}
case $1 in
    start) start ;;
    stop) stop ;;
    restart) stop; start ;;
    empty) stop; rm -rf "$data"; start ;;
esac
