#!/bin/sh
# Starts the server the way the official image does, then the partner and the worker. A machine stops when its
# first program ends, and an operator may restart the server, so this program is not the server itself.
#
# The server comes first and alone. Its lock file outlives a power cut. If another program of the same user has
# the process number that is written there, the server takes it for a second server and does not start.
docker-entrypoint.sh postgres &
until pg_isready -q -h 127.0.0.1 -d shop; do sleep 0.2; done
gosu postgres node /srv/partner/partner.js &
/srv/shop/worker.sh start
while :; do
    sleep 3600 &
    wait $!
done
