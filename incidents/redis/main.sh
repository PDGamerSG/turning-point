#!/bin/sh
# A machine stops when its first program ends, and an operator may restart Redis, so this program is not Redis.
/incident/redis.sh start
while :; do
    sleep 3600 &
    wait $!
done
