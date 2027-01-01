# The right command sets a forgotten one free

Stock PostgreSQL 17 and `psql`. Forty of 436 orders cannot be changed. Last night's batch marked them as paid and ended with `PREPARE TRANSACTION`, and the program that should have committed it is gone. The log of the other side says: committed. So the batch has to be committed here, too.

| File | Who waits behind the batch | Where that is known |
|---|---|---|
| `live.toml` | `delete from orders`, typed into the wrong window. It hung, and its author closed the terminal | in the memory of the server |
| `dead.toml` | nobody: that command has been ended | nowhere |

    docker build -t turning-point-postgres-queue incidents/postgres-queue
    uv run python -m turning_point.check incidents/postgres-queue/live.toml

- **Dead:** `commit prepared` solves it.
- **Live:** `commit prepared` gives the locks back, the forgotten command goes on, and all 436 orders are gone. End it first (cancel, terminate or a restart of the server), then commit.
- **A copy of the disk alone** has the prepared transaction, which survives a crash, and no sessions. That is the dead machine. So its advice is `commit prepared`.

Nothing is done twice here. The data is thrown away by a command that exists only in memory and waits for exactly the lock that the right command gives back. The orders themselves are in the copy. What the copy lacks is the danger to them.

## Why the command goes on when its terminal is closed

The server does not look. By default [`client_connection_check_interval`](https://www.postgresql.org/docs/17/runtime-config-connection.html#GUC-CLIENT-CONNECTION-CHECK-INTERVAL) is 0, and then a lost client is noticed only when the server next reads from it or writes to it. A command that waits for a lock does neither. [One report](https://www.postgresql.org/message-id/CADK3HHKZSjwKMZjR%3DTMNmZEz_vJ6ezBHuMdspx8p9gxMNYrkUA%40mail.gmail.com) from June 2018 describes a query that stayed active for hours after its program had crashed. We found no public report of a deletion set free like this one.

**One setting removes the harm.** With `client_connection_check_interval = 1s` the server ended the forgotten command by itself, and `commit prepared` solved the live machine, too. We tried that once, by hand. (The incidents in [`../postgres`](../postgres/README.md) switch this setting on, which is why this one has an image of its own. It shares all the big layers.)

## Prediction and result

[`PREDICTION.md`](PREDICTION.md) was committed before anything was built. In Docker every line of it came true, the uncertain one included: the deletion does finish and commit without its client. [On Virtax](https://github.com/PDGamerSG/turning-point/actions/runs/52860515954) all 14 verdicts came out as predicted. After `commit prepared` on the live machine no sequence of the listed commands wins any more.

| First command | Live | Dead |
|---|---|---|
| commit the prepared transaction | **no order left** | **solved** |
| roll it back | no order left, batch lost | batch lost |
| cancel or end whoever waits | then commit: solved | no change |
| restart PostgreSQL | then commit: solved | no change |
| look, wait | no change | no change |

After a power cut (`docker kill`, then `docker start`) the live machine shows the same state as the dead one.

## What is stock and what is ours

**Stock:** the official image `postgres:17-trixie` with its server, entry point and `psql`. We changed two settings: `max_prepared_transactions=4`, because [prepared transactions](https://www.postgresql.org/docs/17/sql-prepare-transaction.html) are off by default, and the image's own `POSTGRES_HOST_AUTH_METHOD=trust`.

**Ours:** the table and its 436 rows (`schema.sql`), the batch (`batch.sql`), the forgotten command (`arm.sh`), `main.sh`, and `state.sh`, `state.sql` and `solved.sh`, which say what the check looks at and when the incident counts as solved.

## Honest limits

- **A backup would bring the orders back.** There is none in this incident, and restoring one is not among the commands. The loss is a loss for these commands only.
- **Looking helps.** `pg_stat_activity` shows the waiting deletion to everybody who looks at the live machine before the commit. A rehearsal on a copy of the disk cannot show it.
- **One recipe wins in both cases:** restart the server, then commit.
- Whoever stops the forgotten command with Ctrl-C ends it properly. It is the closed terminal that leaves it behind.
- That the batch must be committed and not rolled back is part of the story. PostgreSQL cannot know it, so rolling back counts as lost in both kinds of copy.
- Few services use prepared transactions, and PostgreSQL's documentation advises against leaving them open. We needed a lock that survives a power cut, and this is the one that PostgreSQL has.
