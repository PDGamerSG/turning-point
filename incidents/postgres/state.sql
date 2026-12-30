-- All that can still matter, without process numbers and times. :'orders' is what the bank has received.
with sessions as (
    select a.application_name as who,
        case when wait_event_type = 'Lock' then 'waits for a lock' else state end as state,
        array(select distinct b.application_name from pg_stat_activity b
              where b.pid = any (pg_blocking_pids(a.pid)) order by 1) as behind
    from pg_stat_activity a
    where datname = 'bank' and backend_type = 'client backend' and pid <> pg_backend_pid()
), orders as (
    select split_part(line, ' ', 1)::int as payout, split_part(line, ' ', 2)::int as amount, count(*) as times
    from regexp_split_to_table(:'orders', E'\n') line where line <> '' group by 1, 2
)
select jsonb_strip_nulls(jsonb_build_object(
    'sessions', (select coalesce(jsonb_agg(to_jsonb(s) order by who, state), '[]') from sessions s),
    'accounts', (select jsonb_agg(to_jsonb(a) order by id) from accounts a),
    'to_pay', (select coalesce(jsonb_agg(to_jsonb(p) order by id), '[]') from payouts p),
    'booked', (select coalesce(jsonb_agg(to_jsonb(b) order by payout), '[]') from booked b),
    'bank', (select coalesce(jsonb_agg(to_jsonb(o) order by payout), '[]') from orders o),
    'beyond_repair', (select 'the bank has received payout ' || payout || ' more than once'
                      from orders where times > 1 limit 1)
));
