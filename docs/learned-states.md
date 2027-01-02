# When two machines look the same

In [queue dead](../incidents/postgres-queue/README.md), PostgreSQL has 436 orders and none
show as paid. Roll back the prepared transaction. There are still 436 orders and none
show as paid. The repair check fails both times.

If we describe the machine by those counts, the old solver can say **NO EFFECT**.
In a simulation using the [recorded table](../results/incidents/postgres-queue-dead.json),
the default audit missed the mistake in 69 of 100 seeds. The full recording gives **DANGER**.
Before rollback, committing the batch pays 40 orders and solves the incident.
After rollback, no sequence of listed commands does that in the recorded table.

## Try the same next command

Save a Virtax point before rollback and another after it. Each holds the files,
processes and memory. Open a copy of each and try commit. The two outcomes differ.
That one command is a *witness* that we need two rows in the table.

The learner looks at the JSON from `state` and whether `passes` succeeds.
It runs the check in a separate copy and throws it away. Even if `look` prints
a process table, the learner never uses that output. With `--see nothing` it
gets only the grade. A [settled signal](your-own-incident.md) can tell it when
to look without revealing what is running.

For each row the learner saves a way there. It tries commands and power cuts,
looking for sequences that tell rows apart. It follows lost rows too.
The final test tries up to `extra` more inputs from each row, then all the witnesses.
After one more input it uses just the tests needed to tell the predicted row from
the others. This is the [Wp method](learn-referee.md#why-the-smaller-suite-keeps-the-condition).
A mismatch can reveal a missing row. Each repeat uses its own copies from the
same starting point. Paths within a repeat can share a saved beginning.
Conflicting repeats, persistent failures or unfinished rows mean no answer.

Working backwards from rows that pass gives a shortest repair in the table.
A power cut can reveal a difference. It never counts as a repair step.

## What passed the tests

The saved field `certified` means the required tests passed. It does not mean
that the learner measured the size of the real machine or ruled out a race.

**If copies behave like the original, the machine is deterministic under the
listed commands and power cuts, and it has at most `extra` more distinguishable
states than the learner found, a table that passed gives the right answer for
every sequence of those inputs.**

Testing cannot prove that bound. A counter that matters only on the hundredth try
can hide from short tests. Repeats can expose a race but cannot prove determinism.
A larger `extra` can make the tests grow exponentially. The table says nothing about
unlisted repairs or damage that neither the observations nor the grade can reveal.

## What a copy can hide

After a power cut the learner waits for `ready` and then for `settled` before
reading the state. The thin queue files wait until every other client in the
shop database is gone or waiting for a lock. The thin batch file counts batch
clients and checks that all their sessions are blocked on locks. The learner
uses only the signal to decide when to look. An early signal can still let a
race through, for example while a cancellation is taking effect.

The three thin descriptions and their grades do not read the hostname or wall
clock directly. The checks do use lock timeouts. A [new name or a clock jump](what-a-copy-changes.md)
can change what software does. The learner compares the visible description
when it reopens a whole copy for a command or a grade. A change that always
stays hidden can still fool it. With `--see nothing` there is no visible
description to compare.

## Public runs

[Predictions](../incidents/LEARNED-PREDICTION.md) came first. A refusal is never a hit.
These are the numbers of the [second version](https://github.com/PDGamerSG/turning-point/actions/runs/53162546535)
on free GitHub runners, with `extra = 1` and two repeats. No repeat disagreed and no step failed.
"Agree" means the same verdict as the table that was solved with the full description, in every state
that the same commands lead to.

| Incident | What it saw | States | Verdicts that agree | Copies, predicted | Copies | Minutes |
|---|---|---:|---:|---:|---:|---:|
| Queue dead | counts and grade | 3 | 21 of 21 | 1,327 | 1,335 | 8 |
| Queue dead | grade alone | 3 | 21 of 21 | 1,327 | 1,327 | 8 |
| Queue live | counts and grade | 5 | 35 of 35 | 2,063 | 2,063 | 13 |
| Queue live | grade alone | 4 | 35 of 35 | 2,447 | 2,459 | 16 |
| Batch live, [third run](https://github.com/PDGamerSG/turning-point/actions/runs/53166449644) | booked lines and grade | 6 | 35 of 35 | about 2,900, a repeat | 2,903 | 19 |

**Three machines at once.** In the [failover](../incidents/failover/README.md) each copy is a whole group: primary,
standby and shop, captured at one instant. The learner saw two numbers, the confirmed orders and how many of them
are on the server now in charge. It found the four states we predicted. The start and the moment after
"stop the old primary" look the same. "Promote the standby" tells them apart: only the second copy passes.
The cause is an old connection that the shop still holds, and nothing the learner saw mentions it. All five verdicts
from the start and the shortest way out are as [recorded](../results/failover/table.json). We cannot compare the
later states, because that recording stops at the loss. The first version of the learner took 3,633 machines (predicted: about 3,600) and
44 minutes ([run](https://github.com/PDGamerSG/turning-point/actions/runs/53160626057), [result](../results/learned/failover-first.json)).
The repaired version came to the same states and verdicts with 2,553 machines in 39 minutes
([run](https://github.com/PDGamerSG/turning-point/actions/runs/53167973867), [result](../results/learned/failover-counts.json)).

**The old solver on the same thin description,** in the same run: for queue dead it says that
"roll it back" has **NO EFFECT**, and its audit found nothing ([output](../results/learned/queue-dead-old-solver.txt)).
The learner says **DANGER**, as the full description does. For queue live, batch live and the failover the old
solver refused: its audit saw a difference.

The [first version](https://github.com/PDGamerSG/turning-point/actions/runs/53160161928) gave the same
states and verdicts for the two queue incidents and needed a quarter to two thirds more copies. For batch live both versions found
the six states we predicted, but gave no answer: the full table stops at a double booking, and we had
not said how to compare there. The [third run](../incidents/LEARNED-PREDICTION.md#what-the-runs-of-batch-live-showed-and-its-third-run)
is a repeat with that settled, and no test of a prediction.

## The same test, with exactly one writer

A shop holds a connection to the old primary. A firewall blocks new
connections. A second shop restarts and loses its connection. Both have
three waiting orders. We kept the original shop check below, including a
new order. The [new check](../incidents/one-writer/passes.sh) also tries a
local insert as the shop on each running database and rolls it back.
The standby must take writes. The old primary must be stopped or read-only.

**No single command tells the shops apart by this grade.** Each of the five
commands and a power cut failed the combined check from both starts. After
promotion alone, both servers took writes in both groups. The shop check
alone passed after the restart. The learner's process receives those separate
lines. The [code](../turning_point/check.py) discards them. Only the combined
grade goes into the table. Someone reading the lines can already tell the
difference. In the first four draws the time until the second learner
started could also give a hint.

| Two commands on fresh machines | Kept connection | Restarted shop |
|---|---|---|
| Promote then stop | Fail, 0 of 3 on the new server | Pass, 3 of 3 |
| Stop then promote | Pass, 3 of 3 | Pass, 3 of 3 |

As [predicted](../results/learned/one-writer/prediction.json), promotion was
**DANGER** with the old connection, with six rows. All three customers got
receipts. No listed command in the table brings their orders to the new
server. After the restart, promotion was **SAFE** with four rows. One step
remained, to stop the old primary. A power cut brings that writer back.
These answers cover every sequence only under the [conditions above](#what-passed-the-tests),
including at most seven and five distinguishable states respectively.
Testing cannot establish those bounds.

The [owner](../scripts/prove_one_writer.py) seals the assignment, the order
of the groups and the order of the preliminary tests with a random salt.
It grades each single input and each pair twice in separate copies. Each
learner starts in a new process and directory with one set of machine IDs
and the same runbook. The first directory is deleted before the next starts.
The owner keeps the first answer in memory. Both learners have access
to the same worker. This does not guard against hostile code.

The owner saves both answers before opening the draw. It then runs both
orders on both kinds of shop in four new groups that were never copied.
Each gets the full check. The counts above are for orders 41 to 43 before
the check tries order 900.

On the originals a wrapper counts commands sent through the engine's
`timeout` after installation. It starts before readiness checks, the fault
and the shop restart. It misses boot, its own installation and direct shell
inspections. The counts, service process IDs and start times stayed the
same from the end of setup through learning. The worker's machine, disk,
point and network IDs also matched.

The [first attempt](https://github.com/PDGamerSG/turning-point/actions/runs/53206475163/job/164771674346)
gave **no answer**. All six Docker cases passed. The preliminary checks let
learning start on A. After 335 minutes the timer stopped the experiment.
B and the repeats never started. The [log](../results/learned/one-writer/failed/53206475163.log.txt)
shows the same 30,251 events and 1,644 state rows over the last 21 minutes
sampled. We cannot tell where it stalled. The [saved file](../results/learned/one-writer/failed/53206475163.json)
still says setup. It contains only the initial checkpoint. The child log was
lost. The draw and salt are gone, so this seal can never be opened. This
attempt does not count as a hit.

For the [new run](https://github.com/PDGamerSG/turning-point/actions/runs/53245728437)
we added a stall check and raised the storage pool from 48 to 72 GiB.
A separate [investigation with the shop type known](https://github.com/PDGamerSG/turning-point/blob/6d0c3c8a91d339deb95cb0dd103611bf5a5020c0/results/learned/one-writer/open.json)
found one disagreement and one stall on 48 GiB. The [stall log](https://github.com/PDGamerSG/turning-point/blob/6d0c3c8a91d339deb95cb0dd103611bf5a5020c0/results/learned/one-writer/open-stall.log.txt)
shows the 48 GiB pool was full for existing disks. Virtax had 177 free
segments and reserved 192 for new work. One write waited over 150 seconds
for space. In one copy the shop machine took over ten seconds to write.
The other two machines finished their test writes within 200 milliseconds.
The shop can report a failed repair when its ten seconds run out.

The learner then waited for a room after a slot leaked. The first timeout
most likely had the same cause. We cannot prove it because the first child
log was lost. None of the open runs counts as a blind trial.

We also ran [two open checks for 35 minutes](https://github.com/PDGamerSG/turning-point/actions/runs/53283274145)
with the original grade, six rooms and 48 GiB. Both reached the diagnostic
time limit. Neither counts as a trial. The [restarted shop](../results/learned/one-writer/diagnosis/restarted.txt)
kept moving through grade 373 and 2,238 machine starts. On the [kept shop](../results/learned/one-writer/diagnosis/kept.txt)
a sync timed out. Grades 271 and 272 disagreed after stop and three promotions.
The last count was 1,647 starts and two counterexamples. A grade then waited
over 1,032 seconds to open a room. The [stack and journal](../results/learned/one-writer/diagnosis/stall.txt)
show a wait for a slot and a full pool. There were no grade retries for exit
126. Both shops retried one command after Virtax reported the wrong phase.

A local test reproduced the leak. If a grade was cancelled while it waited
for a room, the room could finish opening and hold its slot while other
tasks waited for it. We applied the [existing fix](https://github.com/PDGamerSG/turning-point/pull/104)
to close that room before passing on the cancellation. The 72 GiB pool
remains in use for blind trials. We found no evidence of extra states.

For the last draw we gave each learner 140 minutes. The owner saved the
[opening and both logs](../results/learned/one-writer/logs/recovery) in a
directory that neither learner could read. It printed only the seal until
both answers were saved. The workflow collects the directory even on a
timeout. A lost runner could still prevent upload.

The starts below count machines opened by the learner. Minutes include
setup and fresh checks.

| Job | Kept connection | Starts, kept | Starts, restarted | Minutes | Evidence |
|---|---|---:|---:|---:|---|
| [First](https://github.com/PDGamerSG/turning-point/actions/runs/53245728437/job/164896001521) | A | 7,569 | 3,921 | 175.1 | [Result](../results/learned/one-writer/first.json) |
| [Repeat 1](https://github.com/PDGamerSG/turning-point/actions/runs/53245728437/job/164952399626) | A | 7,569 | 3,789 | 138.2 | [Result](../results/learned/one-writer/repeat-1.json) |
| [Repeat 2](https://github.com/PDGamerSG/turning-point/actions/runs/53245728437/job/164952399501) | A | 7,569 | 3,789 | 168.5 | [Result](../results/learned/one-writer/repeat-2.json) |
| [Repeat 3](https://github.com/PDGamerSG/turning-point/actions/runs/53245728437/job/164952399524) | A | 7,569 | 3,789 | 138.3 | [Result](../results/learned/one-writer/repeat-3.json) |
| [After the fix](https://github.com/PDGamerSG/turning-point/actions/runs/53287706055/job/165030110103) | A | 7,569 | 3,789 | 168.8 | [Result](../results/learned/one-writer/recovery.json) |

All five completed draws here agreed on the grades and rows. In each draw all
50 verdicts across both tables agreed with the [model](../scripts/model_one_writer.py).
Each [seal in the logs](../results/learned/one-writer/logs) matched the saved
plan and salt. All five happened to put the kept connection in A. The
learner always took A first, so these runs leave the reverse order untested.
The preliminary tests took B first once and A first four times.

With the old connection each draw used 12 more starts than the estimate
of 7,557. After the restart the first draw matched the estimate of 3,921.
The other four took 132 fewer. They reached the passing row by promoting
first during discovery. The first draw reached it by stopping first.
The other four tested 277 distinct sequences there instead of 279.

Six grading attempts failed. In repeat 1 Virtax refused a command after
a cut then wait, and another after promotion, primary restart, cut then stop.
In repeat 3 it refused one after promotion, stop then cut. The last draw
had three more refusals when grading these paths.

- Stop, restart primary, restart shop.
- Restart primary, cut, restart shop, stop.
- Stop, wait, restart shop, promote.

Virtax reported the wrong machine phase each time. All six retries succeeded.
The learner logs show 20, 26, 27, 41 and 37 resume retries while pauses
finished. There was one more in the preliminary tests of repeat 1. No grades
conflicted in the five completed blind draws.

## Two live clusters that look the same

Both shops show zero receipts and three waiting orders. A firewall rule on the
primary rejects new connections and leaves open ones alone. We restart one
shop after the rule takes effect. The other keeps its connection. When a new
connection works again, the checkout sends waiting orders on its old connection
if it still has one. This shop, the fault and the runbook are ours.

**One promotion in a copy already tells the two shops apart.** What takes the rest of the
hour is the other half of the answer: after the wrong promotion no listed command helps, and
which commands help before it.

The [owner](../scripts/prove_learn_group.py) draws the assignment and prints a
SHA-256 hash of the assignment and a random salt. It tries promotion alone and
stopping the primary before promotion, twice each, in separate copies. A miss
or a disagreement stops the trial. A separate process gets the six machine IDs
and the same runbook for both groups. It gets no assignment, setup commands,
counts, copy results or full table. It has its own client and output directory.
Both processes have access to the same worker. This separation relies on the
code they run. It cannot keep a hostile program from inspecting the machines.

The learner can promote the standby, stop or restart the old primary,
restart the shop, or wait. The learner also tests power cuts. It
waits for the services to settle and gets only a pass or fail in a disposable
copy. The state command would fail if called. The grade tries another order
and checks the receipts on the server that takes orders now. **It can pass
with two writers.** It never checks that the old primary has stopped accepting
writes. SAFE here applies only to this grade and the listed commands, subject
to the [assumptions above](#what-passed-the-tests).

The owner opens the seal once both certified answers are on disk. It checks
that each service still has the same process ID and start time and that all
machines are running. A wrapper logs commands sent through the engine in each
guest. The owner tests the wrapper in copies and reads the originals through a
separate shell. It also compares the worker's machine, disk, network and point
IDs before and after. Then it promotes on fresh groups of each kind, never
captured, and asks the shop's write route for orders 41 to 43.

All four [jobs](https://github.com/PDGamerSG/turning-point/actions/runs/53173147159)
passed. With the connection kept, the learner found four rows and called
promotion **DANGER**. In each fresh group the shop confirmed all three orders,
but the promoted server had **none**. After a restart the learner found two
rows and called promotion **SAFE**. That server had **all three**. Stopping
the primary first saved all three in every paired copy test. No original
logged a learner command or changed its service process. The restart of one shop belongs to
the setup and came before the log.

The starts count machines in groups the learner opened. The minutes cover
the whole experiment, including setup, copy tests, fresh checks and cleanup.
They exclude building and installing Virtax.

| Job | Kept connection | Starts, kept | Starts, restarted | Minutes | Evidence |
|---|---|---:|---:|---:|---|
| [First](https://github.com/PDGamerSG/turning-point/actions/runs/53173147159/job/164665453281) | A | 3,849 | 969 | 59.1 | [Result](../results/learned/live/first.json) |
| [Repeat 1](https://github.com/PDGamerSG/turning-point/actions/runs/53173147159/job/164689105718) | A | 3,849 | 969 | 69.9 | [Result](../results/learned/live/repeat-1.json) |
| [Repeat 2](https://github.com/PDGamerSG/turning-point/actions/runs/53173147159/job/164689105740) | B | 3,873 | 969 | 59.9 | [Result](../results/learned/live/repeat-2.json) |
| [Repeat 3](https://github.com/PDGamerSG/turning-point/actions/runs/53173147159/job/164689105729) | B | 3,849 | 969 | 65.4 | [Result](../results/learned/live/repeat-3.json) |

The [prediction](../results/learned/live/prediction.json) got the rows,
verdicts and restarted cost right. The kept case took 12 or 36 more starts
than the estimate of 3,837. The tables have the same answers despite the
different costs. With one extra state assumed and two repeats, no grades
conflicted.

No full attempt failed. In [repeat 2](https://github.com/PDGamerSG/turning-point/actions/runs/53173147159/job/164689105740)
Virtax refused a command while trying two waits and another while grading
promotion, stop, promotion. It reported the wrong machine phase both times.
Both retries succeeded. All four logs also show resume requests that had to
wait for a pause to finish. We cannot attribute the full cost difference to
retries. Even the runs without a failed learner step exceeded the estimate.

Each job uses one worker in a throwaway cluster, Virtax 0.1.28 with
[our patches](../virtax-patch/README.md). For a live group, use
`--own-network --machine primary=ID --machine standby=ID --machine app=ID`
with `python -m turning_point.learn FILE --see nothing`. For a single
machine use `--machine ID`. Live learning preserves the clock. A group
pauses together for capture and resumes before learning. A separate guard
can resume it if the learner is killed. A hard kill can leave labelled
points or copies behind. The guard cannot recover a failed host.

## Earlier work

Learning from snapshots is not new. We add a verdict on repair commands for a live
incident, which can span several machines.

- [Henrix (2015)](https://www.cs.ru.nl/masters-theses/2015/M_Henrix___Performance_improvement_in_automata_learning.pdf)
  studied checkpoints for learning. [L-SCALE (Giraud and others, 2026)](https://doi.org/10.1145/3793654.3793755)
  uses coverage and incremental snapshots.
- [L# (2022)](https://doi.org/10.1007/978-3-030-99524-9_12) learns by finding witnesses of difference.
- The W-method of [Vasilevskii (1973)](https://doi.org/10.1007/BF01068590)
  and [Chow (1978)](https://doi.org/10.1109/TSE.1978.231496) tests under a state bound.
  [Vaandrager and Melse (2025)](https://arxiv.org/abs/2410.19405) show a stronger result
  based on how states can be reached.
- [MaceMC](https://www.usenix.org/legacy/event/nsdi07/tech/killian/killian.pdf)
  searches for the critical transition where recovery becomes impossible.
- [eXplode](https://www.cs.columbia.edu/~junfeng/papers/explode-osdi06.pdf)
  can merge states by a signature the checker supplies.
  [CMC](https://www.usenix.org/legacy/events/osdi02/tech/full_papers/musuvathi/musuvathi.pdf)
  hashes standardized states and can omit selected memory.
- [Tango](https://doi.org/10.1145/3678890.3678908) uses coverage to infer when different
  paths reach equivalent states.
