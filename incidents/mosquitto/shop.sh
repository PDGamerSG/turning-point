#!/bin/sh
# The shop sends tonight's three orders from its list.
for order in 1 2 3; do
    mosquitto_pub -i shop -u shop -P shop -q 1 -t orders -m "order $order" || exit 1
done
