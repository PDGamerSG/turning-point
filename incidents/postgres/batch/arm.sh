#!/bin/sh
# arm.sh live       the batch waits behind a console that somebody left open
# arm.sh dead       the same, but the batch has been killed
# arm.sh prepared   the batch has done its work and is prepared; a console that wants one look waits behind it
set -eu
waits() { # until a query answers yes
    for _ in $(seq 100); do
        [ "$(psql -U postgres -d books -Atc "select $1")" = t ] && return
        sleep 0.1
    done
    echo "never happened: $1" >&2
    exit 1
}
session() { echo "exists (select from pg_stat_activity where application_name = '$1' and $2)"; }
console() {
    PGAPPNAME=console setsid -f gosu postgres sh -c "(echo \"begin; update runs set note = 'checking'
        where id = 417;\"; sleep infinity) | psql -U postgres -d books" > /tmp/console.log 2>&1 < /dev/null
}

touch /srv/batch/log
chown -R postgres:postgres /srv/batch
if [ "$1" = prepared ]; then
    gosu postgres /srv/batch/run.sh 417-prepared
    waits "exists (select from pg_prepared_xacts where gid = 'batch-417')"
    PGAPPNAME=console setsid -f gosu postgres psql -U postgres -d books \
        -c "select state from runs where id = 417 for update" > /tmp/console.log 2>&1 < /dev/null
    waits "$(session console "wait_event_type = 'Lock'")"
    exit
fi
console
waits "$(session console "state = 'idle in transaction'")"
gosu postgres /srv/batch/run.sh 417
waits "$(session batch "wait_event_type = 'Lock'")"
if [ "$1" = dead ]; then
    pkill -KILL -f 'f /srv/batch/417.sql'
    waits "not $(session batch true)"
fi
