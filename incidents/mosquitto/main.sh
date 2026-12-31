#!/bin/sh
# The first program. It starts the broker and the warehouse and is neither of them.
/incident/broker.sh start && echo up > /run/ready
/incident/warehouse.sh start
while :; do
    sleep 3600 &
    wait $!
done
