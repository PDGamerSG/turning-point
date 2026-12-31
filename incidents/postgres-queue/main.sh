#!/bin/sh
# Starts the server the way the official image does. A machine stops when its first program ends, and an
# operator may restart the server, so this program is not the server itself.
# Prepared transactions are off by default. Whoever uses them has to allow them.
docker-entrypoint.sh postgres -c max_prepared_transactions=4 &
while :; do
    sleep 3600 &
    wait $!
done
