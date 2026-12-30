#!/bin/sh
# A command that has just got its lock is neither done nor waiting. Give it a moment.
busy="select count(*) from pg_stat_activity where datname = 'shop' and backend_type = 'client backend'
    and pid <> pg_backend_pid() and wait_event_type is distinct from 'Lock'"
for _ in $(seq 50); do
    [ "$(psql -X -U postgres -d shop -Atc "$busy")" = 0 ] && break
    sleep 0.1
done
exec psql -X -U postgres -d shop -At -v ON_ERROR_STOP=1 -f /incident/state.sql
