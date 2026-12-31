# "Who blocks whom" comes back empty

In our [forgotten delete](../incidents/postgres-queue/README.md) somebody could say: just look who is waiting. On 31 December 2026 we ran the usual queries for that. **Two public ones return no row at all**, although a session waits with `delete from orders`. We arranged this incident, and we knew the answer when we ran them.

| Query, on PostgreSQL 17.12 | The waiting delete | The same delete behind an ordinary open session |
|---|---|---|
| [PostgreSQL wiki, blocked and blocking activity](https://wiki.postgresql.org/wiki/Lock_Monitoring), last edited 15 October 2024 | **0 rows** | shown |
| [GitLab's runbook, tree of who blocks whom](https://runbooks.gitlab.com/patroni/postgresql-locking/), last changed 4 August 2026 (`ee8e66dd`) | **0 rows** | shown |
| `pg_locks` where not granted, the first query on the wiki's page | a process waits for a transaction. Not for which one, and not what it wants to do | the same |
| the full list, `pg_stat_activity` | shown: waits for a lock, `delete from orders` | shown |

An agent chose the pages by a fixed rule, without knowing what is broken ([the rule](https://github.com/PDGamerSG/turning-point/blob/run/first-three/docs/first-three-commands.md)). In our two other PostgreSQL incidents both queries work.

**Why.** The blocker is a prepared transaction. It has no process. The manual says so in two places: [`pg_locks.pid`](https://www.postgresql.org/docs/17/view-pg-locks.html) is null for it, and [`pg_blocking_pids()`](https://www.postgresql.org/docs/17/functions-info.html) gives 0. Both queries join the two sides on the process number, and a join on null drops the row. This is not a fault of PostgreSQL. It needs prepared transactions, which are off by default. That their `pid` is empty has been [written about before](https://www.dbi-services.com/blog/be-careful-with-prepared-transactions-in-postgresql/) (2021).

**What a careful operator finds next.** One more step is enough, if it is the right one: the full session list. `pg_prepared_xacts` shows only the batch, and here everybody knows about the batch. In a short search we found no public runbook that names it for a session that is blocked.

## A query that does not lose it

One line, for a first look. A 0 means: a prepared transaction, look into `pg_prepared_xacts`.

```sql
select pid, pg_blocking_pids(pid), left(query, 60) from pg_stat_activity where cardinality(pg_blocking_pids(pid)) > 0;
```

With the name of the prepared transaction: [`scripts/who_blocks_whom.sql`](../scripts/who_blocks_whom.sql). In our incident it says:

```
 blocked_pid | blocked_statement  | blocking_pid |           blocked_by
         105 | delete from orders |            0 | prepared transaction batch-417
```

The wiki's query needs two small changes: `IS DISTINCT FROM` in place of `!=` between the two process numbers, and `LEFT JOIN` for the blocking activity.

We tried all of them on five machines: the live incident, its dead twin where nobody waits, an ordinary block, a lock on the whole table, and after a restart of PostgreSQL. Only on 17.12. [Every output](../results/blocking-queries.txt). To repeat it, with both public queries read from their pages:

```sh
docker build -t turning-point-postgres-queue incidents/postgres-queue
scripts/blocking_queries.sh
```

**What it does not say.** The query shows that a delete waits. That finishing the batch lets it loose is still for the reader to see.
