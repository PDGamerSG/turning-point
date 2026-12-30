#!/bin/sh
# arm.sh live   the worker has called the partner and waits for the answer
# arm.sh dead   the worker was killed just before it called, and has been started again
set -eu
sql() { psql -X -U postgres -d shop -Atc "$1"; }
until_yes() { # until a command succeeds
    for _ in $(seq 100); do
        eval "$1" && return
        sleep 0.1
    done
    echo "never happened: $1" >&2
    exit 1
}
if [ "$1" = dead ]; then
    # Hold the table for a moment, so that the job stands still at its first step.
    PGAPPNAME=hold setsid sh -c "(echo 'begin; lock table payouts;'; sleep infinity) |
        psql -X -U postgres -d shop" > /dev/null 2>&1 < /dev/null &
    until_yes "[ \"\$(sql \"select state from pg_stat_activity where application_name = 'hold'\")\" = 'idle in transaction' ]"
fi
sql "select from graphile_worker.add_job('send_payout', json_build_object('payout', 17))"
if [ "$1" = live ]; then
    until_yes "wget -qO- http://127.0.0.1:8088/ | grep -q '\"working_on\":1'"
    exit
fi
until_yes "[ \"\$(sql \"select count(*) from pg_stat_activity where wait_event_type = 'Lock'\")\" = 1 ]"
pkill -KILL -f bin/graphile-worker
sql "select from pg_terminate_backend((select pid from pg_stat_activity where wait_event_type = 'Lock'))"
sql "select from pg_terminate_backend((select pid from pg_stat_activity where application_name = 'hold'))"
pkill -f 'sleep infinity'
until_yes "! /srv/shop/worker.sh runs"
/srv/shop/worker.sh start
until_yes /incident/ready.sh
