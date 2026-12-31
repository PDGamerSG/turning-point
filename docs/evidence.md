# The evidence in full

The [README](../README.md) shows the short version. `uv run python scripts/published_numbers.py` prints the numbers of the tables from the committed files.

## Software that is not ours

We arranged these incidents. By the times of our own commits, each prediction in this table was written before its incident was built, or, for the two by test users, before its first test. Both were pushed together, so nobody else can check the order; what can be checked is that no solve on Virtax had run. Two of them were written by [test users who knew nothing of the project](your-own-incident.md#has-a-stranger-managed-it), automated agents, and solved on Virtax at the first attempt ([Redis](https://github.com/PDGamerSG/turning-point/actions/runs/52873092333), [Mosquitto](https://github.com/PDGamerSG/turning-point/actions/runs/52874733019)).

| | A copy of the disk recommends | On the live machine | As predicted? |
|---|---|---|---|
| [PostgreSQL, a forgotten delete](../incidents/postgres-queue/README.md) | commit the batch | **every order is lost** | yes |
| [Graphile Worker, a locked job](../incidents/graphile-worker/README.md) | force-unlock the worker. [Its documentation](https://worker.graphile.org/docs/admin-functions) offers this for workers that are gone, and warns: not for live ones | **the partner gets the order twice** | yes |
| [Mosquitto, a new password](../incidents/mosquitto/README.md), by a test user | send the orders again | **every order is booked twice** | yes |
| [Redis, every write refused](../incidents/redis/README.md), by a test user | nothing. It looks healthy, and 36 orders are gone | a restart loses them, two other commands save all | yes |
| [etcd, out of space](../incidents/etcd/README.md) | compact or disarm | the same: **the disk copy is right** | the advice yes, two details no |

The advice itself ends the same way without any copying: we armed fresh machines on Virtax, took no point of them, and gave each once what the table or the copy of the disk recommends. [55 of 55](https://github.com/PDGamerSG/turning-point/actions/runs/52862958078), on 11 routes, ended as the tables predict. This does not test that no other sequence wins; that rests on the solver.

**One run was inconclusive.** Graphile Worker with a live worker was solved three times. Two runs came out as above. [One](https://github.com/PDGamerSG/turning-point/actions/runs/52860182765) left force-unlock open: PostgreSQL would not start in most copies after a power cut, because our image could give its old process number to another program. The workflow showed that run as green, which was wrong. Image and workflow are repaired. In two repeats ([1](https://github.com/PDGamerSG/turning-point/actions/runs/52866656502), [2](https://github.com/PDGamerSG/turning-point/actions/runs/52866659475)) every incident of this page was solved again without a gap, and force-unlock lost both times.

These are mistakes of an operator, not faults of the software. PostgreSQL here has prepared transactions switched on; they are off by default, and few services use them. `client_connection_check_interval` is at its default of 0, so the server does not notice the closed terminal. Set to `1s` it did, in one trial by hand; it depends on the kernel reporting the closed connection. A `lock_timeout` or `statement_timeout`, both also off by default, would have ended the waiting delete as well. In the forgotten delete and in Graphile Worker the control with dead work turns out right on both kinds of copy. A look at the list of sessions shows the waiting delete, a backup would restore the orders, and a partner that recognises a repeated order would not pay twice. The scripts and the checks around the software are ours.

## Another example: the database is stuck, which session do you end?

Stock PostgreSQL 17, unchanged. The shop can save nothing. Its way is blocked by the session `payouts`. That one waits for `laptop`, a change somebody typed and never committed. What nobody sees in the list of sessions: `payouts` has already sent the money and is only booking it.

```
postgres-which-session: 8 positions, 138 machines

  DANGER    cancel what payouts is doing  no sequence of these commands wins any more
  DANGER    end payouts                   no sequence of these commands wins any more
  DANGER    end whoever blocks shop       no sequence of these commands wins any more
  NO EFFECT cancel what laptop is doing   changes nothing that the state shows
  SAFE      end laptop                    solves it
  DANGER    restart PostgreSQL            no sequence of these commands wins any more
  NO EFFECT run the payouts again         changes nothing that the state shows
  NO EFFECT wait                          changes nothing that the state shows

Shortest way out: end laptop

DANGER holds for these commands only, and as far as the state command tells. What it calls beyond repair was tested one command deep: 24 tries from 3 positions, 0 repaired it.
```

[Solved on real Virtax](https://github.com/PDGamerSG/turning-point/actions/runs/52840147037) from [one small file](../incidents/postgres/incident.toml). Nobody told the solver that ending `payouts` is wrong: it tried every sequence and none came back from there. The payout script, the tables and the checks are ours, and the harm rests on a bank that acts on every order it gets. A copy of the disk alone gives no wrong advice here. It gives none, because nothing in it is waiting any more.

**Where a copy without the memory misleads.** The same database, another incident: a batch that books 436 lines waits behind a forgotten console. It is still alive.

| | Best first command | A copy of the disk alone recommends |
|---|---|---|
| [Batch alive](../incidents/postgres/batch-live.toml) | end the console | **run the file again** |
| [Batch dead](../incidents/postgres/batch-dead.toml) | end the console, or run the file again | run the file again |
| [Control: the same batch, its unfinished work kept on disk](../incidents/postgres/batch-prepared.toml) | commit the prepared work | commit the prepared work |

On the live machine the wrong advice loses nothing by itself: the second batch only waits in line and can still be cancelled. But it sets a trap. After it, ending the console, which was the right command a moment ago, books 872 lines, and none of the listed commands takes that back. In the control only the place of the unfinished work differs, and both kinds of copy agree. One longer recipe wins whether the batch is alive or dead: end both sessions, then run the file. [Run](https://github.com/PDGamerSG/turning-point/actions/runs/52841604767), [tables](../results/incidents/).

## One incident, solved

`export_job-1`: a file with claims has stopped at row 327 of 436. The run is still alive in the worker's memory. The insurer books every file it receives, so the file must arrive exactly once. The same instant again, for the two rival commands:

| The same instant, tried in | `batches resume 8050` | `batches resubmit 8050` |
|---|---|---|
| a whole copy: memory, processes and disk | **solves it** | the claims are booked twice, and no command takes that back |
| a copy of the disk alone | does nothing: the run is gone | **solves it** |
| the machine that was never copied | **solves it** | the claims are booked twice |


This is part of what `turning_point.play` prints (4 of 14 positions):

```text
export_job-1: 14 positions, 11 can be won, 3 proven lost, 0 open
263 machines, 119 merges. Audit: 6 merges entered the other way, 72 moves compared (6 of them power cuts), 0 different; 33 commands from 3 lost positions, 0 repaired one

  0  won in 1   <<< files-only advice loses
                  the start
       state      service claims, postgres: running
                  memory of claims (line): paused, request 8050, row 327, not sent
                  partner received 8044, 8047, 8048: once
       best       batches resume 8050 -> 2 | svc restart claims -> 2
       loses      batches resubmit 8050 -> 1 | batches resubmit 8047 -> 5
       files say  batches resubmit 8050 -> 1. LOSES: it throws the win away

  1  PROVEN LOST: the partner has already received 8050 more than once
       reached by batches resubmit 8050
       changed    partner received 8050: twice
                  gone: memory of claims (line): paused, request 8050, row 327, not sent

  2  SOLVED
       reached by batches resume 8050
       changed    partner received 8050: once
                  gone: memory of claims (line): paused, request 8050, row 327, not sent
       best       nothing more to do
       loses      batches resubmit 8050 -> 1 | batches resubmit 8047 -> 5
       files say  solved, stop here. Right

  6  won in 1   (only after a power cut)
       reached by [power cut]
       changed    gone: memory of claims (line): paused, request 8050, row 327, not sent
       best       batches resubmit 8050 -> 2
       loses      batches resubmit 8047 -> 11
       files say  batches resubmit 8050 -> 2. This keeps the win
```

`-> 1` means "leads to position 1". In a files-only copy (position 6) the run is gone, so sending the file again is right there. On the machine that was copied, the same command makes the insurer book the claims twice.

The table comes from [this public run](https://github.com/PDGamerSG/turning-point/actions/runs/52848155595) and is saved in [results/tables](../results/tables/export_job-1.json). Reading all of it needs only [uv](https://docs.astral.sh/uv/), no Virtax:

```sh
uv run python -m turning_point.play --table results/tables/export_job-1.json
```

## The incidents of our own

**Whole copies against files-only copies, without any AI.** Six kinds of problem, ten seeds each. Both rival commands were scored in whole copies and in files-only copies of the same instant, and on machines that were never copied. [Public run](https://github.com/PDGamerSG/turning-point/actions/runs/52769143045), [details and raw data](../results/README.md).

| Work in question | Whole copies agree with the machine that was never copied | Files-only copies agree |
|---|---|---|
| still alive in memory (4 kinds) | 40 of 40 | 0 of 40 |
| already dead (the same 4 kinds) | 40 of 40 | 40 of 40 |
| waiting in memory behind a bad job | 20 of 20 | 10 of 20 |
| control: the fault is in a file | 20 of 20 | 20 of 20 |
| **all** | **120 of 120** | **70 of 120** |

We wrote these problems, and chose five of the six kinds because memory matters in them. The totals describe this set. They do not say how often files-only copies are wrong in general.

**Solved tables.** Fourteen incidents, two of each kind, solved in public runs ([six kinds](https://github.com/PDGamerSG/turning-point/actions/runs/52848155595), [`held_lock`](https://github.com/PDGamerSG/turning-point/actions/runs/52849841158)). Tables: [`results/tables/`](../results/tables).

| | |
|---|---|
| Positions | 521: 407 can be won, 110 proven lost. 4 were left open on purpose, where more and more imports wait in one line. 35 can only be reached through a power cut |
| Machines | 10,923. Without merging equal states we estimate 963 million, and 17 billion more for `held_lock-0` alone |
| Audit of the merges | 84 merged positions entered the other way, half of them through a power cut. 1,176 commands and 84 power cuts compared, 0 different |
| Commands that seem to do nothing | 114 given three times in a row, 0 did something after all |
| Audit of the losses | 1,822 commands run from all 110 lost positions, 0 repaired one |
| Independent check | [`turning_point.paper`](../turning_point/paper.py), a second model of the rules that shares no code with the room or the solver, agrees with every move. Its author also wrote the room, so it cannot find a misunderstanding they share |

The first official run left merges through a power cut out of its audit. A reviewer noticed. With the audit repaired, six kinds were solved again, and every table came out the same.

What does the best command according to a copy of the disk alone do on the real machine? At the start of each incident:

| Kind | Work still alive | Work already dead |
|---|---|---|
| `export_job`, `unsent_buffer` | **loses the incident** (2 of 2) | right (2 of 2) |
| `sign_off` | **may lose it**: of the commands it rates equally good, some lose | right |
| `leader_lease`, `held_lock` | wins, but takes longer (2 of 2) | right (2 of 2) |
| `poison_job` (the waiting jobs are only in memory) | has no advice (2 of 2) | |
| `wrong_config` (control: the fault is in a file) | right (2 of 2) | |

So the harm is real but specific: it needs unfinished work that lives only in memory, and a repetition that cannot be taken back. Over all 414 positions of the 25 published incidents, every loss had such work. That gives [a rule for operators: when is a copy of the disk enough?](when-is-a-disk-copy-enough.md) Over the 351 positions that need no power cut to reach and where a command is still needed, files-only advice was as good as the table's in 49, wasted commands in 187, and said "solved, stop" too early in 101. In 6 it lost the incident, in 4 part of its advice did, and in 4 it had none. These are the kinds we wrote ourselves; the software of others is in the first section. `uv run python scripts/published_numbers.py` prints every number in these tables from the committed files.

**Two rules without thinking.** On the 168 problems of the exam, "always continue the work" passes 108 and "always do it again" passes 60 ([run](https://github.com/PDGamerSG/turning-point/actions/runs/52844811431), [answers](../results/rules.jsonl)). The best fixed list of commands for each kind, the same whether the work is alive or dead, would pass 132 on paper. "Continue, and do it again only if the machine refuses" passes 144 ([run](https://github.com/PDGamerSG/turning-point/actions/runs/52856553927)) without ever asking for the state. So a student below that has not shown that it looks. We wrote this down before opening any student's score.

**Training.** The exam is fixed in [docs/exam-plan.md](exam-plan.md), and [what each outcome would mean](exam-result.md) was written before anybody opened a score, and so was [an addendum](exam-addendum.md) that names the weak points of the exam. The untrained student has sat it, and we have not opened its scores. The trained ones have not.
