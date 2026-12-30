#!/bin/sh
# Starts the server the way the official image does, then the partner and the worker. A machine stops when its
# first program ends, and an operator may restart the server, so this program is not the server itself.
docker-entrypoint.sh postgres &
gosu postgres node /srv/partner/partner.js &
until pg_isready -q -h 127.0.0.1 -d shop; do sleep 0.2; done
/srv/shop/worker.sh start
while :; do
    sleep 3600 &
    wait $!
done
