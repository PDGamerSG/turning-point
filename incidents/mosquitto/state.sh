#!/bin/sh
# All that can still matter: which orders are booked, which wait in the broker's memory, which of them are also on
# the disk, and whether the broker lets the warehouse in. "1+" is order 1 twice or more: a third time makes nothing
# worse, and with exact numbers "send them again" would lead to new states without end.
db=/data/broker/mosquitto.db
orders() {
    grep -ao 'order [0-9]' "$1" 2> /dev/null | cut -d' ' -f2 | sort | uniq -c \
        | awk '{ printf "%s%s", $2, ($1 > 1 ? "+" : "") }'
}

on_disk=$(orders $db)
# The broker does not tell what waits. So let it write its memory down, read that, and put the old file back.
rm -f /run/before.db
[ -e $db ] && mv $db /run/before.db
if pkill -USR1 -x mosquitto; then
    for _ in $(seq 50); do [ -e $db ] && break; sleep 0.1; done
    waiting=$(orders $db)
fi
rm -f $db
[ -e /run/before.db ] && mv /run/before.db $db

if mosquitto_pub -i probe -u warehouse -P "$(cat /data/warehouse.password)" -t probe -n > /dev/null 2>&1
then let_in=true; else let_in=false; fi

booked=$(orders /data/booked)
lost=
case $booked in *+*) lost=', "beyond_repair": "the warehouse has booked an order twice"' ;; esac
echo "{\"booked\": \"$booked\", \"waiting_in_memory\": \"$waiting\", \"waiting_on_disk\": \"$on_disk\", \"warehouse_let_in\": $let_in$lost}"
