# Is the worker dead? A locked job in stock Graphile Worker

[Graphile Worker](https://worker.graphile.org) 0.18.1 is a job queue on PostgreSQL (MIT licence). Both are the official packages, unchanged. One job, a payout, has been locked for a while, and nobody has been paid.

| File | What is wrong | Where the unfinished work lives |
|---|---|---|
| `live.toml` | the worker has called the payment partner, and the partner has not answered yet | in the worker, and at the partner |
| `dead.toml` | the worker was killed just before it called. A new one runs, but the job is still locked by the old one | nowhere |

    docker build -t turning-point-graphile-worker incidents/graphile-worker
    uv run python -m turning_point.check incidents/graphile-worker/live.toml

On the disk both are the same: one job, locked, first attempt, and no payment. When a worker dies, its jobs stay locked for 4 hours. For this case Graphile Worker [documents](https://worker.graphile.org/docs/admin-functions) `force_unlock_workers`, and warns that it must not be used on a worker that is alive.

- **Dead:** force-unlock is right. The new worker takes the job and pays once.
- **Live:** force-unlock is wrong at once. The worker has a second place free, takes the same job again within 2 seconds, and the partner has two orders. None of the commands takes one back. Waiting was right.
- **A copy of the disk alone** boots with a new worker and a job locked by nobody who still exists. That is the dead machine, whichever one it was made from. So its advice is force-unlock.

The right command on the dead machine leads to exactly the state in which the live one starts.

## Prediction and result

[`PREDICTION.md`](PREDICTION.md) was committed before anything was built. In Docker, every line of it came true: each command, live and dead, and 17 longer ways, some through a power cut (`docker kill`, then `docker start`: the disk stays, the memory is gone). `tests/test_incidents.py` holds them all. Docker cannot copy a running machine, so "no sequence wins any more" was tried there only for a few sequences. The solver on Virtax tried all of them: 30 positions for each machine, 366 and 367 machines, no difference in the audits, and every verdict as predicted ([run](https://github.com/PDGamerSG/turning-point/actions/runs/52856367054)). After force-unlocking on the live machine, no sequence of the listed commands wins any more.

| First command | Live | Dead |
|---|---|---|
| force-unlock | **two orders, lost** | one order, solved after a wait |
| look, run now, mark as completed, start, restart PostgreSQL | no change | no change |
| stop | still winnable, in four more commands | still winnable |
| wait | **solved** | no change |

After a power cut the live machine shows the same state as the dead one.

## What is stock and what is ours

**Stock:** the images `postgres:17.12-alpine` and `node:24.24.0-alpine` (only its `node` program), and `graphile-worker` 0.18.1 from npm with the dependencies in `package-lock.json`. The worker is started with its own command line. We changed two settings, both documented: `--jobs 2`, where 1 is the default, and the PostgreSQL image's `POSTGRES_HOST_AUTH_METHOD=trust`.

**Ours**, all of it in this folder:

| File | What it is |
|---|---|
| `tasks/send_payout.js` | the job: one query, then one HTTP call |
| `partner.js` | the payment partner, 30 lines: takes 90 seconds for an order and carries out every order it receives |
| `schema.sql` | one table with one payout |
| `worker.sh` | starts and stops the worker. To stop is to ask, wait 10 seconds and then kill, as `docker stop` does |
| `main.sh`, `ready.sh` | start everything at boot, and say when it is up |
| `arm.sh` | adds the job. For `dead` it holds the table for a moment, so that the worker can be killed before its call |
| `state.sh`, `state.sql`, `solved.sh` | what the check looks at, and when the incident counts as solved |

There is no rule for "beyond repair" here. That two orders cannot be made one has to be found by trying.

## One run without an answer

The live machine was solved three times on Virtax with the first image. Two runs called force-unlock a DANGER. [The third](https://github.com/PDGamerSG/turning-point/actions/runs/52860182765) could not say: most copies after a power cut never became ready, 46 times in all, 10 of 30 positions stayed undecided, and 5 steps of the audit could not be run. The job was green all the same, because the workflow ignored that.

The cause was our image. PostgreSQL leaves `postmaster.pid` on the disk, with its process number. After a power cut `main.sh` started the server and the partner side by side, under the same user. Where the partner got the number that the server had before, the server took it for a second server and did not start. We repeated this in Docker by writing the partner's number into the file. Now the server starts first and alone, and a run with open positions fails. Two repeats with the repaired image ([1](https://github.com/PDGamerSG/turning-point/actions/runs/52866656502), [2](https://github.com/PDGamerSG/turning-point/actions/runs/52866659475)) had no gap, and force-unlock was a DANGER in both. The second has one more position than the others: in a machine that was already lost, the wait of 100 seconds ended just before the partner had finished several orders of 90 seconds.

## Honest limits

- **Patience wins in both cases:** wait, and force-unlock only if the job is still there. That needs somebody to know how long the partner can take. Here it is 90 seconds.
- **It needs a free place.** With a single worker at the default `--jobs 1` the same command did no harm: nobody was free to take the job, and the running worker removed it when it had finished. With two workers, both at the default, the partner got two orders again. We tried both by hand, once each.
- **The partner is part of the machine**, because copies have no network. So a power cut makes it forget an order that it was working on. A real partner is elsewhere and would remember. A copy of the disk would not know of that order either way, and its advice would be the same.
- An idempotency key, by which the partner would ignore the second order, would make force-unlock harmless. The harm rests on a partner without one. The documentation promises that a job runs [at least once](https://worker.graphile.org/docs), so this is a mistake in the job, a common one, and not a defect of Graphile Worker.
- In `dead`, the worker died before its call. Had it died after it, force-unlock would pay twice there too, and nothing on the disk would tell.
- The state does not say how long the partner still needs. All commands but the wait are much shorter than its 90 seconds, so this made no difference in the ways that we tried.
- The state does not show the number of attempts, only whether there are any left. The limit is 25 by default.
- Adding the job a second time (`add_job`) is not among the commands, and neither is a call to the partner to cancel an order.
