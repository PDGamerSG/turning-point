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

**Not run yet.** The result will stand here, whatever it is.
