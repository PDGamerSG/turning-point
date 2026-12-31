#!/bin/sh
# Every order booked once, none waiting, and a new order gets through. Runs in a throwaway copy, so it may send one.
state=$(/incident/state.sh)
case $state in *'"booked": "123", "waiting_in_memory": ""'*) ;; *) exit 1 ;; esac
mosquitto_pub -i shop -u shop -P shop -q 1 -t orders -m "order 9" || exit 1
sleep 1
[ "$(grep -c . /data/booked)" = 4 ]
