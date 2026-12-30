-- All that can still matter, without process numbers and times. :'partner' is the partner's own count.
-- Counts stop at "more than one": it makes no difference whether an order was given twice or five times.
with p as (
    select (j ->> 'done')::int as done, (j ->> 'working_on')::int as working_on, (j ->> 'callers')::int as callers
    from (select :'partner'::json as j) one
)
select jsonb_build_object(
    'jobs', (select coalesce(jsonb_agg(jsonb_build_object(
                 'task', task_identifier, 'locked', locked_at is not null, 'due', run_at <= now(),
                 'gave_up', attempts >= max_attempts) order by id), '[]') from graphile_worker.jobs),
    'worker_runs', :'worker'::boolean,
    'partner', (select jsonb_build_object(
                 'orders', (array['none', 'one', 'more than one'])[1 + least(done + working_on, 2)],
                 'still_working', working_on > 0,
                 'callers_waiting', callers) from p)
);
