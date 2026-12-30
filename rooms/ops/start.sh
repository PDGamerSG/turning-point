#!/bin/sh
# The machine stops when this script ends, so it never does.
while :; do
    /usr/bin/python3 -I -m opsroom.svcd
    echo "the service manager ended ($?); starting it again" >&2
    pkill -KILL -u app
    pkill -INT -u postgres
    sleep 1
done
