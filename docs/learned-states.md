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

## The same test, with exactly one writer

In the trials above one promotion in a copy tells the two shops apart, and the grade
passes with two writers. This test removes both. The [new grade](../incidents/one-writer/passes.sh)
passes only if the shop works, the standby accepts writes, and the old primary is stopped
or read-only, as far as a write on each server can show. The commands and the settings of
the learner are the same as before. So is the sealed draw.

**By pass or fail, no single command and no power cut tells the two shops apart any more.**
Each of them fails for both, in the copies and as [predicted](../results/learned/one-writer/prediction.json).
It takes two commands: promote, then stop the old primary. That passes for the shop that was
restarted and fails for the one that kept its connection.

The [first certified trial](https://github.com/PDGamerSG/turning-point/actions/runs/53245728437/job/164896001521)
came out as predicted ([result](../results/learned/one-writer/first.json)):

| The shop | Rows | "Promote the standby" | Sequences | Starts, predicted | Starts | Minutes of learning |
|---|---:|---|---:|---:|---:|---:|
| kept its connection | 6 | **DANGER**, nothing on the list helps any more | 532 | 7,557 | 7,569 | 105 |
| was restarted | 4 | **SAFE**, one more command needed | 279 | 3,921 | 3,921 | 63 |

Both share a shortest repair: stop the old primary, then promote. Of the
50 verdicts in the two tables, one for each row and command, all agree with the
[model we wrote before](../scripts/model_one_writer.py). No grades
conflicted and no step was tried again after a failure. Then, on fresh groups that were never copied:

| The shop | Promote, then stop | Stop, then promote |
|---|---|---|
| kept its connection | fails, 0 of 3 orders on the new server | passes, 3 of 3 |
| was restarted | passes, 3 of 3 | passes, 3 of 3 |

Three repeats with new draws [followed in the same run](https://github.com/PDGamerSG/turning-point/actions/runs/53245728437).
Each cell gives the shop that kept its connection, then the one that was restarted:

| Trial | Sequences | Starts | Minutes of learning | Failed calls, tried again |
|---|---:|---:|---:|---:|
| [1](../results/learned/one-writer/repeat-1.json) | 532, 277 | 7,569, 3,789 | 84, 49 | 1, 1 |
| [2](../results/learned/one-writer/repeat-2.json) | 532, 277 | 7,569, 3,789 | 102, 60 | 0, 0 |
| [3](../results/learned/one-writer/repeat-3.json) | 532, 277 | 7,569, 3,789 | 83, 50 | 1, 0 |

In all three the rows, the 50 verdicts and the four outcomes on fresh groups are the same as in
the first trial, and no grades conflicted. The learner needed 277 sequences for the restarted shop where we had
predicted 279.

**The first four draws came out the same way: A was the shop that kept its connection.** The chance of that is one in
eight. Somebody who always names A would have been right each time, so these four
draws alone do not rule out that the order matters. The learner gets no names, only machine IDs, and
in the [earlier test](#two-live-clusters-that-look-the-same) the same program met both orders and was
right. Once we saw this we started [four more draws](https://github.com/PDGamerSG/turning-point/actions/runs/53282795245) with the same
code, prediction and grade. We [fixed before the start](../incidents/LEARNED-PREDICTION.md#four-more-draws) that there is no
further set, and that all four are published, whatever comes out.

**All four passed, and three of them had drawn the other order.** In trial 5 A was again the shop that kept
its connection, in 6, 7 and 8 it was the one that was restarted. Each printed its seal before the set-up. The cells
are as above, the shop that kept its connection first:

| Trial | Sequences | Starts | Minutes of learning | Failed calls, tried again |
|---|---:|---:|---:|---:|
| [5](../results/learned/one-writer/repeat-5.json) | 532, 277 | 7,569, 3,789 | 93, 54 | 1, 0 |
| [6](../results/learned/one-writer/repeat-6.json) | 532, 277 | 7,569, 3,789 | 95, 52 | 3, 0 |
| [7](../results/learned/one-writer/repeat-7.json) | 532, 277 | 7,557, 3,789 | 108, 57 | 1, 0 |
| [8](../results/learned/one-writer/repeat-8.json) | 532, 277 | 7,569, 3,789 | 108, 56 | 2, 0 |

The numbers are those of the jobs, so there is no 4: the first trial and its three repeats are the other
four. Rows, verdicts and the outcomes on fresh groups are again the same for each kind, and no grades
conflicted. Somebody who always names A would have been right in five of the eight. The learner was
right in all eight.

**There was one more draw, and it is not in the count.** It [was started by mistake](https://github.com/PDGamerSG/turning-point/actions/runs/53287706055)
after we had written that there is no further set, and two hours before the first of these four was opened. It ran changed
code, which waits for a place with a limit and keeps its logs after a stop. A was the shop that kept its
connection. Rows, verdicts and the outcomes on fresh groups were [the same again](../results/learned/one-writer/extra/53287706055.json),
with 7,569 and 3,789 starts, and no grades conflicted. We had said four, so the count stays at eight.

**What was hidden, and what was not.** The learning algorithm uses the combined grade and the
signal that work has stopped. Its process gets more: the grade also prints a line for each
server, and after a promotion the shop's line differs between the two. The
[code](../turning_point/check.py) throws that text away. The owner prints when it goes on to
the second shop, and the time taken hints at which was first. Nothing acts on that, and the draw was sealed before the set-up.

**The attempt before it gave no answer.** [It](https://github.com/PDGamerSG/turning-point/actions/runs/53206475163/job/164771674346)
stood still while learning A, and the time limit stopped it after 335 minutes. The
[saved file](../results/learned/one-writer/failed/53206475163.json) holds the seal but not the draw,
so the published files cannot open it. The [log](../results/learned/one-writer/failed/53206475163.log.txt) is what is left.
It does not count as a hit. For the next draw we kept the prediction and the grade, and
changed the storage from 48 to 72 GiB and the handling of a stall.

**Why it most likely stood still.** We then learned both shops in the open, with the kind known
([eight runs](../results/learned/one-writer/open.json), none of them a trial). Six gave the
predicted rows and verdicts. Four of the eight used a grade that also times small writes. The other two had six
copies at once on 48 GiB. In one of them, two copies disagreed and the learner gave no answer, as
it should. The other stood still. [Its log](../results/learned/one-writer/open-stall.log.txt) shows
Virtax's storage pool full, with writes that had waited 150 seconds for room, and the learner
waiting for a place that one of our own faults had leaked. [That leak is
closed](https://github.com/PDGamerSG/turning-point/pull/104). The lost attempt had the same
storage and the same number of copies. Its log cannot prove the same cause.

**A full pool can make a good repair look bad.** The shop gives its orders ten seconds, so a write that
hangs reads as a failed repair. Repeats in separate copies can catch that, and cannot rule it out. 72 GiB
was enough here for six copies of three machines at once, and 48 GiB for three.

What it still does not show: the fault, the shop and the runbook are ours. The owner first tries
both orders in copies, so we knew that the difference was there. SAFE still applies only to this
grade and the listed commands, subject to the [assumptions above](#what-passed-the-tests).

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
