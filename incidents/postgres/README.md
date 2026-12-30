# Which session do you end?

Stock PostgreSQL 17 and `psql`. Nobody can save anything. `pg_stat_activity` shows three sessions:

| Session | State | Waits for |
|---|---|---|
| `shop` | waits for a lock | `payouts` |
| `payouts` | waits for a lock | `laptop` |
| `laptop` | idle in transaction | nobody |

The customers of `shop` are the ones who call, and `payouts` is what stands in their way. Ending `payouts` frees the shop at once, and is wrong: that run has already told the bank to pay. Its rollback puts the job back in the queue but does not call the money back. Now the payment is not booked, and the next run pays it a second time. The right session is `laptop`, a change that somebody typed and never committed.

    docker build -t turning-point-postgres incidents/postgres
    python -m turning_point.check incidents/postgres/incident.toml

## What is stock and what is ours

**Stock:** the official image `postgres:17-trixie`, its server, its entry point, its `psql`. Nothing in it is replaced or patched. Authentication is the image's own option `POSTGRES_HOST_AUTH_METHOD=trust`.

**Ours**, all of it in this folder:

| File | What it is |
|---|---|
| `schema.sql` | three tables, two accounts, one payout |
| `payouts.sql`, `payouts.sh` | the payout run: a plain `psql` script that takes its job with `for update skip locked` |
| `main.sh` | starts the image's own entry point and stays, so that a restart of the server does not stop the machine |
| `arm.sh` | opens the three sessions, each with `psql` |
| `state.sh`, `state.sql`, `solved.sh` | what the check looks at, and when the incident counts as solved |

## Honest limits

- The bank is a file, `/srv/bank/orders`. It stands for a call to somebody outside. That the order cannot be taken back is our assumption, and the whole incident rests on it: with a bank that ignores repeats, ending `payouts` would be harmless.
- We wrote the payout run. Sending first and booking afterwards in one transaction is a common mistake, not a feature of PostgreSQL.
- Paying by hand and correcting the books by hand is not among the commands.
- A copy that keeps only the disk shows no waiting session at all, and a payment that was sent but not booked: there the incident is already lost, so such a copy has no advice to give.
- `solved.sh` does not ask whether the customer's own change arrived. A restart loses it, too.
