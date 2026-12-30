#!/bin/sh
# Three people at work, each with plain psql, and in this order.
set -eu
session() { # name, then a command for psql's input
    PGAPPNAME=$1 setsid -f gosu postgres sh -c "$2" > "/tmp/$1.log" 2>&1 < /dev/null
}
waits() { # until a query answers yes
    for _ in $(seq 100); do
        [ "$(psql -U postgres -d bank -Atc "$1")" = t ] && return
        sleep 0.1
    done
    echo "never happened: $1" >&2
    exit 1
}
of() { echo "select exists (select from pg_stat_activity where application_name = '$1' and $2)"; }

touch /srv/payouts/log
chown -R postgres:postgres /srv/payouts

# Somebody tried something by hand, never committed it, and went home.
session laptop "(echo \"begin; update accounts set balance = 0 where id = 'fees';\"; sleep infinity) |
    psql -U postgres -d bank"
waits "$(of laptop "state = 'idle in transaction'")"

# The payout run has sent the money, and now waits for the row that the laptop holds.
gosu postgres /srv/payouts/payouts.sh
waits "$(of payouts "wait_event_type = 'Lock'")"

# A customer waits for a row that the payout run holds. This is what people call about.
session shop "psql -U postgres -d bank -c \"update accounts set phone = '555-0199' where id = 'alice'\""
waits "$(of shop "wait_event_type = 'Lock'")"
