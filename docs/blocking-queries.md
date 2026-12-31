# "Who blocks whom" comes back empty

In our [forgotten delete](../incidents/postgres-queue/README.md) somebody could say: just look who is waiting. On 31 December 2026 we ran what is published for that. **Two published ones return no row at all**, although a session waits with `delete from orders`. We arranged this incident, and we knew the answer when we ran them.

| Query, on PostgreSQL 17.12 | The waiting delete | The same delete behind an ordinary open session |
|---|---|---|
| [PostgreSQL wiki, blocked and blocking activity](https://wiki.postgresql.org/wiki/Lock_Monitoring), last edited 15 October 2024 | **0 rows** | shown |
| [GitLab's runbook, tree of who blocks whom](https://runbooks.gitlab.com/patroni/postgresql-locking/), last changed 4 August 2026 (`ee8e66dd`) | **0 rows** | shown |
| `pg_locks` where not granted, the first query on the wiki's page | a process waits for transaction 742. That is the number of `batch-417` in `pg_prepared_xacts`, for who thinks of looking there. It does not say what the process wants to do | the same, with another number |
| the full list, `pg_stat_activity` | shown: waits for a lock, `delete from orders` | shown |

An agent chose the pages by a fixed rule, without knowing what is broken ([the rule](https://github.com/PDGamerSG/turning-point/blob/run/first-three/docs/first-three-commands.md)). In our two other PostgreSQL incidents both queries work.

**Why.** The blocker is a prepared transaction. It has no process. The manual says so in two places: [`pg_locks.pid`](https://www.postgresql.org/docs/17/view-pg-locks.html) is null for it, and [`pg_blocking_pids()`](https://www.postgresql.org/docs/17/functions-info.html) gives 0. Both queries join the two sides on the process number, and a join on null drops the row. This is not a fault of PostgreSQL. It needs prepared transactions, which are off by default. All of this is known, see the post below.

**What a careful operator finds next.** One more step is enough, if it is the right one: the full session list. `pg_prepared_xacts` shows only the batch, and here everybody knows about the batch. In a short search we found no public runbook that names it for a session that is blocked.

## Queries that do not lose it

One line, for a first look. **It is not ours:** a [post by dbi services](https://www.dbi-services.com/blog/be-careful-with-prepared-transactions-in-postgresql/) of 26 February 2021 runs essentially this query on such a case, gets `{0}`, and then looks into `pg_prepared_xacts`. A 0 means: a prepared transaction.

```sql
select pid, pg_blocking_pids(pid), left(query, 60) from pg_stat_activity where cardinality(pg_blocking_pids(pid)) > 0;
```

If you want the name of the prepared transaction in the same row: [`scripts/who_blocks_whom.sql`](../scripts/who_blocks_whom.sql). It takes the blockers from `pg_blocking_pids()` and looks up which prepared transaction holds a conflicting lock on the same thing.

```
 blocked_pid | blocked_statement  | blocking_pid |           blocked_by
         105 | delete from orders |            0 | prepared transaction batch-417
```

The wiki's query keeps the row with two small changes: `IS DISTINCT FROM` in place of `!=` between the two process numbers, and `LEFT JOIN` for the blocking activity. It still does not compare lock modes.

## Eight cases, on PostgreSQL 17.12 only

| Case | The two published queries | One line | With the name |
|---|---|---|---|
| **the live incident:** one session waits for the prepared transaction | **0 rows, 0 rows** | `{0}` | batch-417 |
| its dead twin: nobody waits | 0, 0 | 0 rows | 0 rows |
| an ordinary open session blocks | both show it | its process | its statement |
| a lock on the whole table, behind the prepared transaction | 0, 0 | `{0}` | batch-417 |
| after a restart of PostgreSQL | 0, 0 | `{0}` | batch-417 |
| a second prepared transaction holds a lock that does not conflict | 0, 0 | `{0}` | only batch-417. The repaired wiki query names both |
| an advisory lock, held by a prepared transaction | 0, 0 | `{0}` | advisory-7 |
| **two sessions wait** for the same prepared transaction | **1 row, 2 rows:** the second waits for the first. The first appears as the blocker, with its `delete from orders`. The prepared transaction is not named | `{0}` and the first session | batch-417 and the first session |

So the published queries are empty when a prepared transaction is the only blocker. As soon as a second session waits behind the first, they show something, but not the root. [Every output](../results/blocking-queries.txt). To repeat it, with both queries read from their pages:

```sh
docker build -t turning-point-postgres-queue incidents/postgres-queue
scripts/blocking_queries.sh
```

**What we did not check.** Other versions: by the manual the same should hold for 14 to 18. With parallel queries `pg_blocking_pids()` can repeat a number, and the wiki's query can repeat rows. And no query here says what follows: that finishing the batch lets the delete loose is still for the reader to see.
