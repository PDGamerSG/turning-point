#!/bin/sh
# A machine stops when its first program ends, and an operator may restart etcd, so this program is not etcd.
/incident/etcd.sh start
while :; do
    sleep 3600 &
    wait $!
done
