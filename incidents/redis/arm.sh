#!/bin/sh
# 400 orders are in the last good snapshot. Then 36 more arrive, a backup script gives /data to root, and the
# next snapshot fails. From then on Redis refuses every write.
orders() { for n in $(seq "$1" "$2"); do echo "rpush orders order-$n"; done | redis-cli > /dev/null; }
orders 1 400
[ "$(redis-cli save)" = OK ] || exit 1
orders 401 436
chown root:root /data
redis-cli bgsave > /dev/null
for _ in $(seq 50); do
    redis-cli info persistence | grep -q 'rdb_last_bgsave_status:err' && break
    sleep 0.1
done
redis-cli rpush orders order-437 2>&1 | grep -q MISCONF && [ "$(redis-cli llen orders)" = 436 ]
