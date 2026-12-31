#!/bin/bash
# Actions that the authors' course describes in words, or shows for another exercise. Their files hold no script
# for them, so these are ours. Where each comes from: ../README.md.
set -euo pipefail
cd /opt/dbre-academy/labs
. scripts/lib.sh

case "$1" in
commit-correction)
    # The colleague types COMMIT into the back-office console. Its script holds the console's input open.
    docker exec "$DBRE_PROJECT-backoffice-console" bash -c 'echo "COMMIT;" > "/proc/$(pgrep -x sleep)/fd/1"'
    ;;
skip-transaction)
    gtid=$(sqlv replica "SELECT APPLYING_TRANSACTION FROM performance_schema.replication_applier_status_by_worker
                         WHERE LAST_ERROR_NUMBER <> 0")
    [ -n "$gtid" ] || die "no transaction has failed"
    sql replica -e "STOP REPLICA; SET GLOBAL super_read_only = OFF;
                    SET GTID_NEXT = '$gtid'; BEGIN; COMMIT; SET GTID_NEXT = 'AUTOMATIC';
                    SET GLOBAL super_read_only = ON; START REPLICA;"
    ;;
tell-primary)
    # As in the authors' module 7: an empty transaction on the primary for the replica's own GTID.
    primary=$(sqlv primary "SELECT @@GLOBAL.gtid_executed" | tr -d '\n')
    own=$(sqlv replica "SELECT GTID_SUBTRACT(@@GLOBAL.gtid_executed, '$primary')" | tr -d '\n')
    [ -n "$own" ] || die "the replica has no transaction of its own"
    sql primary -e "SET GTID_NEXT = '$own'; BEGIN; COMMIT; SET GTID_NEXT = 'AUTOMATIC';"
    ;;
kill-migration)
    pid=$(sqlv primary "SELECT ID FROM performance_schema.processlist WHERE INFO LIKE 'ALTER TABLE%'")
    [ -n "$pid" ] || die "no migration is running"
    sql primary -e "KILL $pid"
    ;;
kill-every-blocker)
    pids=$(sqlv primary "SELECT DISTINCT blocking_pid FROM sys.schema_table_lock_waits
                         WHERE object_schema = 'shop' AND object_name = 'customers'")
    [ -n "$pids" ] || die "nobody blocks shop.customers"
    for pid in $pids; do sql primary -e "KILL $pid" || true; done
    ;;
migrate-again)
    sql primary -e "SET SESSION lock_wait_timeout = 5;
      ALTER TABLE shop.customers ADD COLUMN marketing_opt_in TINYINT NOT NULL DEFAULT 0;"
    ;;
*)
    die "no such action: $1"
    ;;
esac
