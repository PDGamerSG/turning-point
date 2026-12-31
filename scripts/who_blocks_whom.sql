-- Who blocks whom, prepared transactions included. Read-only. Tried on PostgreSQL 17.12 only.
-- pg_blocking_pids() says who blocks, and 0 for a prepared transaction, because that has no process. The rest only
-- looks for the name: which prepared transaction holds a lock on the same thing, in a mode that conflicts.
with conflicts(mode, with_modes) as (values -- the table of conflicting lock modes in the manual, chapter 13.3
    ('AccessShareLock', '{AccessExclusiveLock}'::text[]),
    ('RowShareLock', '{ExclusiveLock,AccessExclusiveLock}'),
    ('RowExclusiveLock', '{ShareLock,ShareRowExclusiveLock,ExclusiveLock,AccessExclusiveLock}'),
    ('ShareUpdateExclusiveLock',
     '{ShareUpdateExclusiveLock,ShareLock,ShareRowExclusiveLock,ExclusiveLock,AccessExclusiveLock}'),
    ('ShareLock',
     '{RowExclusiveLock,ShareUpdateExclusiveLock,ShareRowExclusiveLock,ExclusiveLock,AccessExclusiveLock}'),
    ('ShareRowExclusiveLock', '{RowExclusiveLock,ShareUpdateExclusiveLock,ShareLock,ShareRowExclusiveLock,
     ExclusiveLock,AccessExclusiveLock}'),
    ('ExclusiveLock', '{RowShareLock,RowExclusiveLock,ShareUpdateExclusiveLock,ShareLock,ShareRowExclusiveLock,
     ExclusiveLock,AccessExclusiveLock}'),
    ('AccessExclusiveLock', '{AccessShareLock,RowShareLock,RowExclusiveLock,ShareUpdateExclusiveLock,ShareLock,
     ShareRowExclusiveLock,ExclusiveLock,AccessExclusiveLock}')
)
select waiting.pid as blocked_pid, left(waiting.query, 60) as blocked_statement, blocker.pid as blocking_pid,
       case when blocker.pid <> 0 then left(blocking.query, 60)
            else 'prepared transaction ' || coalesce(prepared.names, '(see pg_prepared_xacts)') end as blocked_by
from pg_stat_activity waiting
cross join lateral (select distinct unnest(pg_blocking_pids(waiting.pid)) as pid) blocker
left join pg_stat_activity blocking on blocking.pid = blocker.pid
left join lateral (
    select string_agg(distinct p.gid, ', ') as names
    from pg_locks wants
    join conflicts on conflicts.mode = wants.mode
    join pg_locks holds on holds.granted and holds.pid is null and holds.mode = any (conflicts.with_modes)
        and (holds.locktype, holds.database, holds.relation, holds.page, holds.tuple, holds.virtualxid,
             holds.transactionid, holds.classid, holds.objid, holds.objsubid)
            is not distinct from
            (wants.locktype, wants.database, wants.relation, wants.page, wants.tuple, wants.virtualxid,
             wants.transactionid, wants.classid, wants.objid, wants.objsubid)
    -- Every transaction holds a lock on its own number. That number leads to the name.
    join pg_locks own on own.pid is null and own.locktype = 'transactionid'
        and own.virtualtransaction = holds.virtualtransaction
    join pg_prepared_xacts p on p.transaction = own.transactionid
    where wants.pid = waiting.pid and not wants.granted
) prepared on blocker.pid = 0
order by waiting.pid;
