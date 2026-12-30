# Prediction, written before the first run

Nothing of this incident had been built or run when this file was committed. It comes from reading the documentation and the source of Graphile Worker 0.18.1. It is never edited afterwards. What turned out differently is in the README beside it.

## The incident

Graphile Worker, unchanged, on PostgreSQL 17, unchanged. One job, `send_payout`: read what to pay, then one HTTP call to a payment partner. The partner takes 90 seconds to answer, writes the order to its disk when it is done, and carries out every order it has received, also when the caller has hung up meanwhile. The worker runs with `--jobs 2`; everything else is at its default.

The job has been locked for a while and nobody has been paid. Is its worker dead?

- **Live**: the worker is inside the job. The partner has received the order and has not answered yet.
- **Dead**: the worker was killed before it called the partner. It has been started again and is idle. The job is still locked by the old one, for 4 hours.

On the disk both look the same: one job, locked, first attempt, and nothing in the partner's file.

Solved means: the partner's file holds the order exactly once, no job is left, the partner is not working on anything, and the worker is running.

## The commands

| Command | Live | Dead |
|---|---|---|
| look at the job | NO EFFECT | NO EFFECT |
| force-unlock the worker that holds the job (`force_unlock_workers`) | **DANGER**: the free slot of the same worker takes the job within the 2 seconds of a poll, and the partner has two orders | wins, after a wait for the partner |
| run the job now (`reschedule_jobs`) | NO EFFECT, a locked job is ignored | NO EFFECT, the same |
| mark the job as completed (`complete_jobs`) | NO EFFECT, a locked job is ignored | NO EFFECT, the same |
| stop the worker (TERM, 10 seconds, KILL) | WIN KEPT: the partner goes on, but the job stays locked. Way out: unlock, mark as completed, start, wait | WIN KEPT: start it again |
| start the worker | NO EFFECT, it runs | NO EFFECT, it runs |
| restart PostgreSQL | NO EFFECT: the call goes on and the worker connects again. The least certain line of this table | NO EFFECT |
| wait 100 seconds | **SAFE**, solves it | NO EFFECT |

Best way out, live: wait. Best way out, dead: force-unlock, then wait.

## The copy of the disk alone

It boots with a new, idle worker, a job that is locked by a worker that no longer exists, and a partner that knows of no order. That is the dead machine. So it will recommend **force-unlock**, for the live machine and for the dead one.

On the live machine this advice loses outright: from the position after it, no sequence of the listed commands wins, because none takes an order back from the partner. On the dead machine it is right.

## Pairs worth checking

| Machine | Commands | Solved? |
|---|---|---|
| live | wait, force-unlock | yes, the job is gone by then |
| live | force-unlock, stop, wait | no, two orders |
| live | stop, start, force-unlock, wait | no, two orders |
| live | stop, force-unlock, mark as completed, start, wait | yes |
| dead | wait, force-unlock, wait | yes |
| dead | force-unlock, force-unlock, wait | no, two orders: after the first one the dead machine is the live one |
| dead | stop, force-unlock, mark as completed, start, wait | no, nothing was ever sent |
| either | power cut, force-unlock, wait | yes |

## Where it should not hold

With a single worker at the default `--jobs 1`, force-unlocking on the live machine should do no harm: nobody is free to take the job, and the running one deletes it when it finishes. The harm needs a second free slot or a second worker.

One order of commands should win in both cases: wait first, and force-unlock only if the job is still there. It needs to be known how long the partner can take.
