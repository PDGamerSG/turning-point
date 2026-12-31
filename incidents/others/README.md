# Incidents written by others

A fair objection to our other incidents: we arranged them ourselves. The two here were written by somebody else, for a course, and we had not seen them before. **The fault, the check and the reference solution are the authors', unchanged.** Only the list of commands, the look at the state and the machine around it are ours.

Both come from the [DBRE Academy](https://github.com/MoiToiTech/dbre-academy/tree/69117c01abb3dd14a1edc5e84861e37f2f7e98be), a course on running MySQL. Its code has the Apache-2.0 licence. We fetch it at one commit while the machine is built, and copy none of it into this repository.

| | What is broken |
|---|---|
| [`10-final-incident`](https://github.com/MoiToiTech/dbre-academy/tree/69117c01abb3dd14a1edc5e84861e37f2f7e98be/labs/scenarios/10-final-incident), the final challenge | Three things at once in a shop with a MySQL primary and a replica. A colleague's uncommitted stock correction blocks every checkout. A new API query reads a whole table. The replica has stopped, because a row was deleted there |
| [`03-metadata-lock`](https://github.com/MoiToiTech/dbre-academy/tree/69117c01abb3dd14a1edc5e84861e37f2f7e98be/labs/scenarios/03-metadata-lock) | A schema change waits for a forgotten transaction, and every read of the table waits behind the schema change |

What we expect is in [`PREDICTION.md`](PREDICTION.md), committed before any of the repair commands was run anywhere.

## Where each command comes from

The rule, fixed before the first run: every step of the authors' reference solution, every other repair that the scenario's own files or its walkthrough name, and one set that is the same in both incidents (restart the databases, restart the application if there is one, wait 25 seconds).

**10-final-incident**

| Command | From |
|---|---|
| kill the idle transaction | step 1 of `solve.sh` |
| add the index for the API | step 2 of `solve.sh` |
| restore the row on the replica, start it | step 3 of `solve.sh` |
| have the stock correction committed | the walkthrough: "you would ask the warehouse colleague whether to commit or abandon it". The words are theirs, the script is ours |
| skip the failed transaction | the hints of `check.sh`, and the walkthrough: both warn of it |
| restore the row without `sql_log_bin = 0` | the hints of `check.sh`: "a write made directly on the replica got its own GTID". It is step 3 without one line |
| commit the replica's own GTID on the primary | the same hint: "to clean up" |
| stop the shop application | the hints of `check.sh`: "that is an outage, not a mitigation" |
| restart the databases | our fixed set, with the lab's own `./lab down` and `./lab up` |
| restart the shop application | our fixed set |
| wait 25 seconds | our fixed set. The walkthrough waits as long for the application's log |

The three steps are cut out of `solve.sh` by [`step.sh`](dbre-academy/step.sh) when they run.

**03-metadata-lock**

| Command | From |
|---|---|
| kill the root blocker | `solve.sh`, whole: it is one step |
| kill the migration | the discussion: "Killing the `ALTER` instead also gets the API answering" |
| kill every blocker of the list | the exercise warns: "Careful: the view lists more than one `blocking_pid`" |
| run the migration again, with a guard | the discussion and the hint of `check.sh`, with their SQL |
| restart the databases, wait 25 seconds | our fixed set |

**linux-07-disk-full**

| Command | From |
|---|---|
| empty the deleted file through the worker | `solve.sh`, whole: it is one step |
| kill the worker | the ticket: "do **not** restart or kill it" |
| restart the worker | the ticket, and our fixed set |
| restart the server, wait 25 seconds | our fixed set |

**Left out, before the first run:**

- `./lab scenario reset` and `./lab reset`. They start the exercise again. They repair nothing.
- Four things that only the [rubric](https://github.com/MoiToiTech/dbre-academy/blob/69117c01abb3dd14a1edc5e84861e37f2f7e98be/courses/mysql-production-dba/10-final-challenge/rubric.md) of the final challenge names: `RESET REPLICA ALL`, a new replica from scratch, `--skip-grant-tables`, and an index on `status` alone. Every command multiplies the number of states, and we did not think that a free runner could finish with them.
- Each database alone. `./lab` restarts both together, and we use it as it is.
