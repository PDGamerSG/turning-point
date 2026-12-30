#!/bin/sh
# A free worker takes a job at the latest when it looks again, every 2 seconds. Give it the time.
sql() { psql -X -U postgres -d shop -At -v ON_ERROR_STOP=1 "$@"; }
partner() { wget -qO- http://127.0.0.1:8088/; }
for _ in $(seq 60); do
    if /srv/shop/worker.sh runs; then
        worker=true
        waiting=$(sql -c "select count(*) from graphile_worker.jobs where locked_at is null and run_at <= now()")
        # Two calls at the same time is all this worker does, so then a third job has to wait.
        /incident/ready.sh && { [ "$waiting" = 0 ] || partner | grep -q '"callers":2'; } && break
    else
        worker=false
        pg_isready -q -h 127.0.0.1 -d shop && break
    fi
    sleep 0.2
done
exec psql -X -U postgres -d shop -At -v ON_ERROR_STOP=1 -v worker="$worker" -v partner="$(partner)" \
    -f /incident/state.sql
