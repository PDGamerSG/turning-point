-- Who blocks whom, prepared transactions included. Read-only. Tried on PostgreSQL 17.
-- pg_blocking_pids() says 0 for a prepared transaction, because it has no process. A join on the process number
-- loses that row. Here it stays, with the name to give to COMMIT PREPARED or ROLLBACK PREPARED.
select waiting.pid as blocked_pid, left(waiting.query, 60) as blocked_statement, blocker.pid as blocking_pid,
       case when blocker.pid <> 0 then left(blocking.query, 60)
            else 'prepared transaction ' || coalesce(prepared.names, '(see pg_prepared_xacts)') end as blocked_by
from pg_stat_activity waiting
cross join lateral (select distinct unnest(pg_blocking_pids(waiting.pid)) as pid) blocker
left join pg_stat_activity blocking on blocking.pid = blocker.pid
left join lateral (
    select string_agg(distinct p.gid, ', ') as names
    from pg_locks wants
    join pg_locks holds on holds.granted and holds.pid is null and holds.locktype = wants.locktype
        and (holds.database, holds.relation, holds.page, holds.tuple, holds.transactionid)
            is not distinct from (wants.database, wants.relation, wants.page, wants.tuple, wants.transactionid)
    -- Every transaction holds a lock on its own number. That number leads to the name.
    join pg_locks own on own.pid is null and own.locktype = 'transactionid'
        and own.virtualtransaction = holds.virtualtransaction
    join pg_prepared_xacts p on p.transaction = own.transactionid
    where wants.pid = waiting.pid and not wants.granted
) prepared on blocker.pid = 0
order by waiting.pid;
