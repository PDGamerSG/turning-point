#!/bin/sh
# All that can still matter on this machine, as JSON.
[ "$ROLE" = app ] && exec /incident/shop.py state
psql -X -U postgres -d shop -At 2> /dev/null <<'SQL' || echo '{"server": "stopped"}'
select json_build_object(
    'server', case when pg_is_in_recovery() then 'read-only' else 'takes writes' end,
    'orders', (select count(*) from orders),
    'shop_connections', (select count(*) from pg_stat_activity where usename = 'shop'),
    'followed_by', (select count(*) from pg_stat_replication),
    'follows', (select count(*) from pg_stat_wal_receiver where status = 'streaming'));
SQL
