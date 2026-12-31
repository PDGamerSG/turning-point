#!/bin/sh
# arm.sh live   a forgotten `delete from orders` waits for the prepared transaction; its terminal is closed
# arm.sh dead   the same, but the waiting command has been ended
set -eu
sql() { psql -X -U postgres -d shop -Atqc "$1"; }
until_yes() { # until a query answers yes
    for _ in $(seq 100); do
        [ "$(sql "select $1")" = t ] && return
        sleep 0.1
    done
    echo "never happened: $1" >&2
    exit 1
}
psql -X -q -U postgres -d shop -v ON_ERROR_STOP=1 -f /srv/batch.sql
PGAPPNAME=laptop setsid -f psql -X -U postgres -d shop -c 'delete from orders' > /dev/null 2>&1 < /dev/null
until_yes "exists (select from pg_stat_activity where application_name = 'laptop' and wait_event_type = 'Lock')"
# What a terminal does to its programs when it is closed.
pkill -HUP -x psql
while pgrep -x psql > /dev/null; do sleep 0.1; done
if [ "$1" = dead ]; then
    sql "select pg_terminate_backend(pid) from pg_stat_activity where application_name = 'laptop'" > /dev/null
    until_yes "not exists (select from pg_stat_activity where application_name = 'laptop')"
fi
