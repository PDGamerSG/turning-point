#!/bin/sh
# The warehouse books every order it gets, and does not look whether it had it before. Its session at the broker is
# a lasting one: while it is away, the broker keeps the orders for it. When it is refused, it tries again and again.
case $1 in
    run)
        while :; do
            mosquitto_sub -c -i warehouse -q 1 -k 5 -t orders -u warehouse -P "$(cat /data/warehouse.password)" >> /data/booked
            sleep 0.5
        done
        ;;
    start) "$0" run > /dev/null 2>&1 < /dev/null & ;;
    stop) pkill -f 'warehouse.sh run'; pkill -x mosquitto_sub; true ;;
    restart) "$0" stop; "$0" start ;;
esac
