#!/bin/sh
# All 436 orders are there and saved, both settings are as before, a new order goes in, and a snapshot works.
is() { [ "$(redis-cli config get "$1" | sed -n 2p)" = "$2" ]; }
[ "$(redis-cli llen orders)" = 436 ] || exit 1
redis-cli info persistence | grep -q '^rdb_changes_since_last_save:0' || exit 1
is save '3600 1 300 100 60 10000' && is stop-writes-on-bgsave-error yes || exit 1
[ "$(redis-cli rpush orders probe)" = 437 ] && [ "$(redis-cli save)" = OK ]
