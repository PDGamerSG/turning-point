#!/bin/sh
# Is the service of this machine up, and the group as it was on an ordinary day?
sql() { psql -X -U postgres -d shop -Atqc "$1" 2> /dev/null; }
case "$ROLE" in
    primary) [ -n "$(sql "select 1 from orders limit 1")" ] ;;
    standby) [ "$(sql "select count(*) >= 40 from orders")" = t ] ;;
    app) /incident/shop.py running ;;
esac
