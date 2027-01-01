#!/bin/bash
# What can still matter, as JSON.   state.sh final-incident | metadata-lock
#
# A stopped server is read too, or its data would be missing: a second server opens its files through an
# overlay in memory, so the files themselves stay as they are.
set -euo pipefail
shopt -s inherit_errexit
docker info > /dev/null 2>&1  # without Docker everything would look stopped

# Virtax gives each command its own view of what is mounted. What is mounted here has to be seen by Docker.
docker=$(pgrep -xo dockerd)
[ "$(readlink /proc/self/ns/mnt)" = "$(readlink "/proc/$docker/ns/mnt")" ] || exec nsenter -t "$docker" -m "$0" "$@"

IMAGE=dbre-academy/mysql:8.4
LAB=/opt/dbre-academy/labs

up() { [ "$(docker inspect -f '{{.State.Running}}' "$1" 2> /dev/null)" = true ]; }

client() { docker exec -e MYSQL_PWD=dbre-lab-root "$1" mysql -h127.0.0.1 -uroot -N -B --raw -e "$2" 2> /dev/null; }

patient() { # A server that is just starting does not answer yet.
    for _ in $(seq 60); do client "$@" && return; sleep 0.5; done
    echo "$1 does not answer" >&2
    return 1
}

stopped() { # stopped SERVER QUERY
    local at=/run/look-$1 kept
    # Its files cannot change while it is stopped, so one look at them is enough.
    kept=/run/seen-$(docker inspect -f '{{.State.StartedAt}}{{.State.FinishedAt}}' "dbre-$1-1" | cat - <(echo "$@") | sha256sum | cut -c1-32)
    if [ ! -s "$kept" ]; then
        mkdir -p "$at"
        mount -t tmpfs none "$at"
        mkdir "$at/new" "$at/work" "$at/all"
        mount -t overlay none -o "lowerdir=/var/lib/docker/volumes/dbre_$1-data/_data,upperdir=$at/new,workdir=$at/work" "$at/all"
        docker run -d --rm --name "look-$1" --network none -v "$at/all:/var/lib/mysql" \
            -v "$LAB/mysql/$1.cnf:/etc/mysql/conf.d/dbre.cnf:ro" "$IMAGE" > /dev/null
        patient "look-$1" "$2" > "$kept.new"
        docker stop -t 60 "look-$1" > /dev/null
        umount "$at/all"
        umount "$at"
        mv "$kept.new" "$kept"
    fi
    cat "$kept"
}

ask() { if up "dbre-$1-1"; then patient "dbre-$1-1" "$2"; else stopped "$@"; fi; }

is_open() { # Does this account hold a transaction open and do nothing?
    echo "EXISTS (SELECT 1 FROM information_schema.innodb_trx t JOIN performance_schema.processlist p
            ON p.ID = t.trx_mysql_thread_id WHERE p.USER = '$1' AND p.COMMAND = 'Sleep')"
}
COLUMN="EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema = 'shop'
        AND table_name = 'customers' AND column_name = 'marketing_opt_in')"
INDEXES="(SELECT JSON_ARRAYAGG(d) FROM (SELECT GROUP_CONCAT(column_name ORDER BY seq_in_index) d
         FROM information_schema.statistics WHERE table_schema = 'shop' AND table_name = 'orders'
         AND index_name NOT IN ('PRIMARY', 'idx_orders_customer') GROUP BY index_name ORDER BY d) x)"
PAYMENT="(SELECT status FROM shop.payments WHERE id = 4242)"

case "$1" in
final-incident)
    on_primary="'correction_waits', $(is_open backoffice),
        'stock_of_the_50', (SELECT SUM(on_hand) FROM shop.inventory WHERE warehouse = 'TLL' AND product_id BETWEEN 1 AND 50),
        'new_indexes', $INDEXES, 'payment', $PAYMENT"
    on_replica="'new_indexes', $INDEXES, 'payment', $PAYMENT"
    ;;
metadata-lock)
    # The check looks for this number, even after a restart. A health check connects every 3 s.
    # Two looks must not agree while the number is still ahead. Count down in the same query
    # that reads the state, and show when that very query got the number.
    number="'stopped'"
    if up dbre-primary-1; then
        blocker=$(docker exec dbre-primary-1 cat /tmp/dbre-03-metadata-lock/blocker.connid)
        [[ $blocker =~ ^[0-9]+$ ]] || { echo "invalid blocker number" >&2; exit 1; }
        number="CASE
            WHEN CONNECTION_ID() = $blocker THEN 'this look'
            WHEN EXISTS (SELECT 1 FROM performance_schema.threads WHERE PROCESSLIST_ID = $blocker) THEN 'in use'
            WHEN CONNECTION_ID() < $blocker THEN CONCAT($blocker - CONNECTION_ID(), ' to go')
            ELSE 'past' END"
    fi
    waiting="FROM performance_schema.processlist WHERE STATE = 'Waiting for table metadata lock'"
    on_primary="'report_is_open', $(is_open app), 'blocker_number', $number, 'column', $COLUMN,
        'migrations_waiting', (SELECT COUNT(*) $waiting AND INFO LIKE 'ALTER%'),
        'reads_waiting', (SELECT COUNT(*) $waiting AND INFO LIKE 'SELECT%')"
    on_replica="'column', $COLUMN"
    ;;
esac


# The replica may still be connecting, or applying what it has: that ends by itself, so wait for it.
for _ in $(seq 60); do
    primary=$(ask primary "SELECT JSON_OBJECT('gtids', REPLACE(@@GLOBAL.gtid_executed, '\n', ''), $on_primary)")
    gtids=$(jq -r .gtids <<< "$primary")
    replica=$(ask replica "SELECT JSON_OBJECT($on_replica,
        'receives', (SELECT SERVICE_STATE FROM performance_schema.replication_connection_status),
        'applies', (SELECT SERVICE_STATE FROM performance_schema.replication_applier_status),
        'failed_with', (SELECT MAX(LAST_ERROR_NUMBER) FROM performance_schema.replication_applier_status_by_worker),
        'has_all_of_the_primary', GTID_SUBSET('$gtids', @@GLOBAL.gtid_executed),
        'has_transactions_of_its_own', GTID_SUBTRACT(@@GLOBAL.gtid_executed, '$gtids') <> '',
        'super_read_only', @@GLOBAL.super_read_only)")
    if up dbre-primary-1 && jq -e '.receives == "CONNECTING"
        or (.receives == "ON" and .applies == "ON" and .has_all_of_the_primary == 0)' <<< "$replica" > /dev/null
    then sleep 1; else break; fi
done

runs() { if up "$1"; then echo true; else echo false; fi; }

if [ "$1" = final-incident ]; then
    more=$(jq -n --argjson app "$(runs dbre-shop-app)" '{shop_app_runs: $app}')
else
    # What the deploy was told about its migration. The file is in the container, which may be stopped.
    log=$(docker cp dbre-primary-1:/tmp/dbre-03-metadata-lock/migration.log - 2> /dev/null | tar xO 2> /dev/null || true)
    more=$(jq -n --arg log "$(grep -o 'exit=.*' <<< "$log" || echo nothing)" '{the_deploy_was_told: $log}')
fi
jq -cS -n --argjson p "$primary" --argjson r "$replica" --argjson more "$more" \
    --argjson pr "$(runs dbre-primary-1)" --argjson rr "$(runs dbre-replica-1)" \
    '$more + {primary: ($p | del(.gtids) + {runs: $pr}), replica: ($r + {runs: $rr})}'
