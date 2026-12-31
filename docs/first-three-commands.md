# Only the first three commands

Written on 31 December 2026, 10:31 Indian time, before the commands below were run for this page. The rule and the expectation were written at 10:26, before any source was opened.

[Would a careful look do?](would-a-look-do.md) runs every standard command. At night somebody runs the first few. So: does the danger show in the first three commands of a public page on the symptom?

**The rule.** For each symptom the most official public page that a search finds, and from it the first three commands that only read, in the page's order. If it names fewer, we take fewer. An agent chose them. It was not told what is broken in our incidents, nor what we had found.

| Symptom | Page | First commands that only read |
|---|---|---|
| PostgreSQL, waiting for a lock | [PostgreSQL wiki](https://wiki.postgresql.org/wiki/Lock_Monitoring) (the manual's page names none), and [GitLab's runbook](https://runbooks.gitlab.com/patroni/postgresql-locking/) | `pg_locks` where not granted; who blocks whom, with statements; GitLab's tree of who blocks whom |
| Redis, MISCONF | [redis.io](https://redis.io/docs/latest/develop/reference/errors/common/misconf/) | `INFO persistence`; `CONFIG GET dir` |
| restic, repository is locked | [restic's troubleshooting](https://restic.readthedocs.io/en/stable/077_troubleshooting.html), which mentions locks in passing | `check --read-data`; `check`; `repair snapshots --dry-run` |
| Graphile Worker, a job locked for long | [administrative functions](https://worker.graphile.org/docs/admin-functions) | none. It warns to force-unlock only workers that are certainly dead |
| Mosquitto, nothing arrives after a new password | [authentication methods](https://mosquitto.org/documentation/authentication-methods/) | none |

**Expected at 10:26:** PostgreSQL stays shown. Redis stays shown if `INFO persistence` is among them. restic, Graphile Worker and Mosquitto get worse. **Added after reading the pages, before the run:** in the forgotten delete the blocker is a prepared transaction, which has no process. Both queries look for a blocking process, so they may show nothing there.

The same run also asks something about our own tool. restic decides by the name of the machine whether a lock is left over, and every copy gets a new name. We expect that `unlock` removes the dead backup's lock on the original and in no copy. Then our verdict on `unlock` is wrong ([script](../scripts/restic_names.py)).

## The result

[Run](https://github.com/PDGamerSG/turning-point/actions/runs/52905444648), [every output](../results/first-three). We graded it ourselves and knew the answers.

| Live incident | Every standard command | Only what these pages name first |
|---|---|---|
| PostgreSQL, forgotten delete | shown | **hinted:** a process waits for a transaction with a number. What the process wants to do is not there. The two queries for who blocks whom [return no row](blocking-queries.md) |
| PostgreSQL, which session to end | shown | shown |
| PostgreSQL, batch that waits | shown | shown |
| Redis | shown | shown |
| restic | shown | **hinted:** `check` refuses and names the process and the age of the lock, 27 seconds. Whether that process lives, it does not say. The third command does not exist in 0.15.2 |
| Graphile Worker | hinted | **not shown:** the page names no command to look with |
| Mosquitto | hinted | **not shown:** the same |

With every standard command it was 5 shown and 2 hinted. With the first ones it is **3 shown, 2 hinted, 2 not shown**.

**What we expected wrongly:** at 10:26 that PostgreSQL stays shown everywhere. In our main example it does not. The second PostgreSQL query was run in our own words with the same joins; the [later check](blocking-queries.md) used the wiki's own text, with the same result.

**What it does not say.** These are the first commands of a few pages. A good operator does not stop there, and one more command, the full list of sessions or of processes, shows the danger in both hinted cases. The pages for Graphile Worker and Mosquitto are not written for our symptom.
