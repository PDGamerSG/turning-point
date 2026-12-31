#!/bin/sh
# All that can still matter, as JSON.
all=$(redis-cli info persistence | tr -d '\r') || exit 1
info() { echo "$all" | sed -n "s/^$1://p"; }
setting() { redis-cli config get "$1" | sed -n 2p; }
orders=$(redis-cli llen orders)
if [ "$orders" -lt 436 ]; then lost="\"$((436 - orders)) orders were only in memory and are gone\""; else lost=null; fi
echo "{\"orders\": $orders, \"changes_not_saved\": $(info rdb_changes_since_last_save)," \
    "\"saving_now\": $(info rdb_bgsave_in_progress), \"last_snapshot\": \"$(info rdb_last_bgsave_status)\"," \
    "\"refuse_writes_if_it_fails\": \"$(setting stop-writes-on-bgsave-error)\"," \
    "\"snapshot_rule\": \"$(setting save)\", \"folder_belongs_to\": \"$(stat -c %U /data)\"," \
    "\"beyond_repair\": $lost}"
