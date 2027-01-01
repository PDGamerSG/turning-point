# Stuck in stock PostgreSQL

Four incidents in one image. PostgreSQL 17 and `psql` are the official ones; no service in here is ours.

| File | What is wrong | Where the unfinished work lives |
|---|---|---|
| `incident.toml` | a payout run waits behind a forgotten session, and customers wait behind the payout run | in a session |
| `batch-live.toml` | a batch of 436 lines waits behind a forgotten console | in a session |
| `batch-dead.toml` | the same, but the batch was killed while it waited | nowhere |
| `batch-prepared.toml` | the same batch, ended with `PREPARE TRANSACTION`, waits for a decision | on the disk |

    docker build -t turning-point-postgres incidents/postgres
    uv run python -m turning_point.check incidents/postgres/incident.toml

## Which session do you end? (`incident.toml`)

Nobody can save anything. `pg_stat_activity` shows three sessions:

| Session | State | Waits for |
|---|---|---|
| `shop` | waits for a lock | `payouts` |
| `payouts` | waits for a lock | `laptop` |
| `laptop` | idle in transaction | nobody |

The customers of `shop` are the ones who call, and `payouts` is what stands in their way. Ending `payouts` frees the shop at once, and is wrong: that run has already told the bank to pay. Its rollback puts the job back in the queue but does not call the money back. Now the payment is not booked, and the next run pays it a second time. The right session is `laptop`, a change that somebody typed and never committed.

## Is it still running? (`batch-*.toml`)

Run 417 has not been booked, and every line pays money. The table shows no line of it, whether the batch is still waiting or died an hour ago. If it lives, end the console and it finishes by itself. If you run the file again as well, before or after, 872 lines are booked instead of 436 once the console is gone. If the batch is dead, running it again is right.

A copy that keeps only the disk recommends running the file again, dead or alive. On the live machine that is not yet the damage: the second run waits behind the first, and both can still be ended. The damage comes with the obvious next step, ending the console, which lets both through.

`batch-prepared.toml` is the control. It uses the same image and the same lines, but the finished work is a prepared transaction, which survives a crash. So a copy that keeps only the disk must recommend the same first command as a whole copy: `commit prepared`.

## What is stock and what is ours

**Stock:** the official image `postgres:17-trixie`, its server, its entry point, its `psql`. Nothing in it is replaced or patched. Authentication is the image's own option `POSTGRES_HOST_AUTH_METHOD=trust`.

**Ours**, all of it in this folder:

| File | What it is |
|---|---|
| `schema.sql`, `batch/schema.sql` | the tables and a few rows |
| `payouts.sql`, `payouts.sh` | the payout run: a plain `psql` script that takes its job with `for update skip locked` |
| `batch/417.sql`, `batch/417-prepared.sql`, `batch/run.sh` | the batch: `\copy`, one update, and `commit` or `prepare transaction` |
| `main.sh` | starts the image's own entry point and stays, so that a restart of the server does not stop the machine. It switches on two of the server's settings: `client_connection_check_interval=1s` and `max_prepared_transactions=4` |
| `arm.sh`, `batch/arm.sh` | open the sessions, each with `psql` |
| `state.sh`, `state.sql`, `solved.sh`, and the same in `batch/` | what the check looks at, and when the incident counts as solved |

## Honest limits

- **A fixed recipe wins in both `batch-live` and `batch-dead`:** end both sessions, then run the file. A single transaction can always be killed cleanly. In `incident.toml` the same recipe pays twice, because that run has already acted outside the database.
- With the server's default for `client_connection_check_interval`, which is off, a batch whose client is dead still shows as waiting, and the honest look lies. We switched it on.
- The ledger has no unique key, on purpose. With one, the second run would fail instead of paying twice.
- The role `batch` may have two connections. That is a normal setting; here it also keeps the number of states finite.
- The bank is a file, `/srv/bank/orders`. It stands for a call to somebody outside. That the order cannot be taken back is our assumption, and the whole incident rests on it: with a bank that ignores repeats, ending `payouts` would be harmless.
- We wrote the payout run. Sending first and booking afterwards in one transaction is a common mistake, not a feature of PostgreSQL.
- Paying by hand and correcting the books by hand is not among the commands.
- A copy that keeps only the disk shows no waiting session at all, and a payment that was sent but not booked: there the incident is already lost, so such a copy has no advice to give.
- `solved.sh` does not ask whether the customer's own change arrived. A restart loses it, too.
