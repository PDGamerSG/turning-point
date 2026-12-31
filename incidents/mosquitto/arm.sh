#!/bin/sh
# The password of the warehouse is changed in both files, but nobody tells the broker. It still knows the old one,
# refuses the warehouse, and keeps the three orders that the shop sends now.
set -e
sleep 1                                              # the first, good connection of the warehouse makes its session
mosquitto_passwd -b /data/broker/passwords warehouse summer
chown mosquitto:mosquitto /data/broker/passwords
echo summer > /data/warehouse.password
/incident/warehouse.sh restart
sleep 1
/incident/shop.sh
[ ! -s /data/booked ]
