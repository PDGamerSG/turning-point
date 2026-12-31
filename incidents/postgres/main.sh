#!/bin/sh
# Starts the server the way the official image does. A machine stops when its first program ends, and an
# operator may restart the server, so this program is not the server itself.
#
# Two of the server's own settings: notice within a second that a client has died while its query waits, and
# allow prepared transactions, which only batch-prepared.toml uses.
docker-entrypoint.sh postgres -c client_connection_check_interval=1s -c max_prepared_transactions=4 &
while :; do
    sleep 3600 &
    wait $!
done
