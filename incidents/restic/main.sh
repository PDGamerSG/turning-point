#!/bin/sh
# The first program. It starts the server that keeps the repository, and is not the server itself.
hostname backup 2> /dev/null # A machine has the same name after every boot. In Docker it has that anyway.
rest-server --path /srv/repo --no-auth --listen 127.0.0.1:8000 > /run/rest-server.log 2>&1 &
while :; do
    sleep 3600 &
    wait $!
done
