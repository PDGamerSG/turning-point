-- All that can still matter, without process numbers and times.
select jsonb_build_object(
    'sessions', (select coalesce(jsonb_agg(jsonb_build_object('who', application_name, 'command', query,
                     'waits_for_a_lock', wait_event_type is not distinct from 'Lock') order by application_name), '[]')
                 from pg_stat_activity
                 where datname = 'shop' and backend_type = 'client backend' and pid <> pg_backend_pid()),
    'prepared', (select coalesce(jsonb_agg(gid order by gid), '[]') from pg_prepared_xacts),
    'orders', (select count(*) from orders),
    'paid', (select count(*) from orders where state = 'paid')
);
