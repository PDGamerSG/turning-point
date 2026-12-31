#!/bin/sh
# The first program of the machine. It starts the service, and is not the service itself: when the first program
# ends, the machine stops, and then no command could restart the service.
/incident/worker.sh start
while :; do
    sleep 3600 &
    wait $!
done
