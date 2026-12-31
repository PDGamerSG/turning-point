#!/bin/sh
# A batch that has just been started, or has just died, is neither gone nor waiting yet. Give it a moment.
programs() { pgrep -cf 'f /srv/batch/417'; }
count="select count(*) from pg_stat_activity where application_name = 'batch'"
for _ in $(seq 50); do
    all=$(psql -X -U postgres -d books -Atc "$count")
    still=$(psql -X -U postgres -d books -Atc "$count and wait_event_type = 'Lock'")
    [ "$(programs)" = "$all" ] && [ "$all" = "$still" ] && break
    sleep 0.1
done
exec psql -X -U postgres -d books -At -v ON_ERROR_STOP=1 -f /incident/batch/state.sql
