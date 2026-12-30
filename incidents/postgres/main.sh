#!/bin/sh
# Starts the server the way the official image does. A machine stops when its first program ends, and an
# operator may restart the server, so this program is not the server itself.
docker-entrypoint.sh postgres &
while :; do
    sleep 3600 &
    wait $!
done
