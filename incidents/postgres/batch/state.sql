-- All that can still matter, without process numbers and times.
with sessions as (
    select a.application_name as who,
        case when wait_event_type = 'Lock' then 'waits for a lock' else state end as state,
        -- A prepared transaction holds its locks without any session. PostgreSQL shows it as process 0.
        array(select distinct coalesce(b.application_name, 'a prepared transaction')
              from unnest(pg_blocking_pids(a.pid)) one left join pg_stat_activity b on b.pid = one
              order by 1) as behind
    from pg_stat_activity a
    where datname = 'books' and backend_type = 'client backend' and pid <> pg_backend_pid()
), booked as (
    select run, count(*) as lines, count(distinct line) as different, sum(cents) as cents
    from ledger group by run
)
select jsonb_strip_nulls(jsonb_build_object(
    'sessions', (select coalesce(jsonb_agg(to_jsonb(s) order by who, state, behind), '[]') from sessions s),
    'prepared', (select coalesce(jsonb_agg(gid order by gid), '[]') from pg_prepared_xacts),
    'runs', (select jsonb_agg(to_jsonb(r) order by id) from runs r),
    'booked', (select jsonb_agg(to_jsonb(b) order by run) from booked b),
    'beyond_repair', (select 'run ' || run || ' has been booked, and so paid, more than once'
                      from booked where lines > different limit 1)
));
