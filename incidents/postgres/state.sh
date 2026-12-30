#!/bin/sh
# A payout run that has just been started is neither done nor waiting yet. Give it a moment to become either.
runs() { pgrep -cf 'f /srv/payouts/payouts.sql'; }
waiting="select count(*) from pg_stat_activity where application_name = 'payouts' and wait_event_type = 'Lock'"
for _ in $(seq 50); do
    [ "$(runs)" -eq "$(psql -X -U postgres -d bank -Atc "$waiting")" ] && break
    sleep 0.1
done
exec psql -X -U postgres -d bank -At -v ON_ERROR_STOP=1 \
    -v orders="$(cat /srv/bank/orders 2> /dev/null)" -f /incident/state.sql
