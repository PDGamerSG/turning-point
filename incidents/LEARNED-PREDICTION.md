# Predictions for the thin descriptions

We already know the full tables for [queue live](../results/incidents/postgres-queue-live.json),
[queue dead](../results/incidents/postgres-queue-dead.json) and
[batch live](../results/incidents/postgres-batch-live.json). This predicts the learner, not the incidents.
These are guesses before the runs, with `extra = 1` and two repeats. A refusal is never a hit.

| Incident | What is visible besides the grade | States | Hidden pairs | Machines, estimate | Certificate |
|---|---|---:|---:|---:|---|
| queue live | order counts | 5 | 3 | 1,400 | yes |
| queue live | nothing | 4 | 3 | 2,200 | yes |
| queue dead | order counts | 3 | 1 | 850 | yes |
| queue dead | nothing | 3 | 1 | 850 | yes |
| batch live | booked lines by run, up to two bookings | 6 | 6 | 2,500 | yes |

We grouped positions by what they show and whether they pass. We split a group when a command
or cut leads to different groups. For cost, each state has eight inputs including the cut.
Allow 64 two-step paths per state, a move and a grading copy per step, shared prefixes,
then one or more witness steps per path and some replays. The full tables cannot tell us
how much work the learner will reuse. Count machines separately from the old check.

## Shortest witnesses

Numbers are position IDs in the linked tables. Every pair omitted here differs at once.
Another witness of the same length may work too.

| Incident | Pairs | Try this |
|---|---|---|
| queue dead, either view | 0/2 | commit |
| queue live, counts | 0/2, 0/4, 2/4 | commit |
| queue live, grade alone | 0/2, 2/1 | commit |
| queue live, grade alone | 0/1 | cancel the waiter, then commit |
| batch live | 0/1, 0/2, 0/4, 1/2, 1/4 | end the console |
| batch live | 2/4 | run the file again |

With grades alone queue live 1 and 4 are one state. Neither can ever pass.
Batch 5 is a prediction beyond the recording. The old solver stopped at a duplicate.
The learner must keep going. We expect every input there to leave at least two bookings
and a failed grade. No listed command removes ledger lines.

## Verdicts from the start

Both queue views should give the same verdicts. We expect the shortest ways and all
comparable verdicts to agree with the recordings. A missing transition in the recording
cannot count as agreement.

| Command | Queue live | Queue dead |
|---|---|---|
| look | NO EFFECT | NO EFFECT |
| commit the prepared transaction | DANGER | SAFE |
| roll it back | DANGER | DANGER |
| cancel whatever waits for a lock | SAFE | NO EFFECT |
| end whoever waits for a lock | SAFE | NO EFFECT |
| restart PostgreSQL | SAFE | NO EFFECT |
| wait | NO EFFECT | NO EFFECT |

| Command | Batch live |
|---|---|
| cancel the batch | WIN KEPT |
| end the batch | WIN KEPT |
| cancel what the console is doing | NO EFFECT |
| end the console | SAFE |
| restart PostgreSQL | WIN KEPT |
| run the file again | WIN KEPT |
| wait | NO EFFECT |

Queue live takes two commands, for example cancel then commit. Queue dead takes just commit.
Batch live takes just ending the console. Running the file again still leaves a repair,
but ending the console straight after that pays twice.

We expect the old strict check to refuse both live cases. The cut alone hides a change.
On queue dead we predict it will miss the rollback and say NO EFFECT. It might sample the
bad merge and refuse instead. Save its answer either way.

## Three machines with only the order counts

Written before running the learner on [failover](failover/README.md). We know the
[full recording](../results/failover/table.json). We count only this batch of three.
We predict four states with `--extra 1 --repeats 2 --rooms 6 --memory 384 --see state`.

| How to get there | Confirmed | Found | Passes | Positions in the recording |
|---|---:|---:|---|---|
| Start | 0 | 0 | no | 0 |
| Stop the old primary, restart it, or restart the shop, each on its own | 0 | 0 | no | 1, 3, 4 |
| Promote first | 3 | 0 | no | 2 |
| Stop the old primary, then promote | 3 | 3 | yes | 5, 6 |

Only the first two rows need a witness. **Promote the standby** tells them apart in
one step. We expect a power cut at the start to lead to the second row too. We expect
no way out of the third row even when we keep trying commands and cuts there.

From the start we predict DANGER for promotion, SAFE for stopping the old primary,
restarting it or restarting the shop, and NO EFFECT for waiting. The shortest repair
is two commands, for example stop the old primary then promote. We expect the old
strict check on counts to refuse. We expect the learner to give a certificate with
no conflicts. It covers every sequence only if these commands and the cut are
deterministic and there are at most five distinguishable states. Testing cannot
prove the bound.

Compare only the five starting verdicts and one shortest repair, including its length.
The recording stops at position 2. We cannot check what follows it against the
recording. We will leave the full comparison for other incidents alone.

### Cost on one runner

There are six inputs including the cut. The start costs three groups, one to arm
and two to grade. Each new step costs four groups, two tries each with its own
grading copy. A group is three machines. The old check is separate.

| Extra | Distinct sequences including the start | Groups before replays | Machines before replays | Estimated groups with replays | Estimated minutes |
|---:|---:|---:|---:|---:|---:|
| 0 | 13 | 51 | 153 | 51 | 5 |
| 1 | 277 | 1,107 | 3,321 | 1,200 | 107 |

At zero we expect just two states, the start and the loss, with six inputs each.
There is no reason yet to try promotion after a restart. That bound would be wrong.
At one we expect the extra step to expose the hidden difference. Take the four
paths in the table (use stop for row two), append zero to two inputs, then append
promotion or nothing. Count each distinct sequence once. We predict about **3,600
machines** allowing for revisiting prefixes. At eight minutes per 90 groups this
fits in five hours. Two groups can run at once. We will run only extra one and
only the counts view. Time spent grading a closed shop and starting from disk
may change the estimate.

## Second version, written before its runs

The first public run started on 1 January 2027 at 15:39 UTC and had not ended when this was written.
Since then somebody who did not write the learner attacked it. Nine faults were repaired, and the
final test got smaller. So the states, the witnesses and the verdicts above stay as predicted, and
only the cost changes. A replay of the recorded tables gives these numbers of machines. Retries
would add to them.

| Incident | What is visible besides the grade | Machines |
|---|---|---:|
| queue live | order counts | 2,063 |
| queue live | nothing | 2,447 |
| queue dead | order counts | 1,327 |
| queue dead | nothing | 1,327 |
| batch live | booked lines by run | no number, the recording is not complete |

## What the runs of batch live showed, and its third run

In both runs the learner found six states for batch live, and then there was no answer. The full
recording stops at the double booking, because its author calls that beyond repair, so the two tables
could not be compared to the end. We predicted an answer, so this prediction missed twice.

Now the comparison checks only the author's claim at such a state: the learner, which goes on there,
must have found no way out either. Nothing else changed. We have already compared the table of the
second run in this way by hand, and it agreed in all 35 verdicts. So the third run is a repeat and no
test of a prediction. We expect 6 states, about 2,900 machines and the same verdicts.

## Failover again, with the second version

The [first run](https://github.com/PDGamerSG/turning-point/actions/runs/53160626057) used the first version and
came out as predicted: four states, 3,633 machines, all five verdicts and the shortest repair. This second
run only asks whether that holds with the repaired version. We expect the same four states and verdicts
with fewer machines.

## Two live clusters that look the same

Before any live trial, here is the [prediction](../results/learned/live/prediction.json).
Give the learner only the grade and a signal that the shop has settled. Use one
extra state and two repeats. The draw decides which cluster is which.

| Checkout after the firewall change | Promote now | Orders found | Rows | Approximate machine starts |
|---|---|---:|---:|---:|
| Kept its connection | DANGER | 0 of 3 | 4 | 3,837 |
| Restarted | SAFE | 3 of 3 | 2 | 969 |

The costs are estimates from replay, for learning alone. Before learning, try
each path twice in copies. Stopping the primary first should save orders 41 to
43 in both clusters. Stop on a miss or a disagreement. Open the draw only after
both answers are saved. Check promotion again on fresh, uncopied machines.

## The same test, with exactly one writer

[Prediction before the run](../results/learned/one-writer/prediction.json).
Keep the shop check, including order 900. Require a local write on the promoted
server and a stopped or read-only old primary. Each shop should fail at the
start and after any one command or cut. Promote then stop should save orders
41 to 43 only after the shop restart. Stop then promote should save them in
both. We expect both fresh groups and copies to agree for each order.

Here is the hand model. H starts with the connection held. U starts without
it. S is waiting with the primary stopped. After promotion, L has lost the
orders on the new server, T has them with two writers and W has them with
one. Only W passes. Another promotion leaves the new server in charge.
A cut drops the connection and boots the old primary. Promotion and orders
survive on disk.

| From | Promote | Stop | Restart primary | Restart shop | Wait | Cut |
|---|---|---|---|---|---|---|
| H | L | S | U | U | H | U |
| U | T | S | U | U | U | U |
| S | W | S | U | S | S | U |
| L | L | L | L | L | L | L |
| T | T | W | T | T | T | T |
| W | W | W | T | W | W | T |

Promotion should be DANGER from H and SAFE from U with one stop still
needed. Both shortest repairs take two commands. We expect two certified
answers. The claim for every sequence requires faithful copies, deterministic
commands and cuts, and at most seven distinguishable states from H or five
from U. Tests cannot prove those assumptions.

[Replay](../scripts/model_one_writer.py) with six rooms, one extra state
and two repeats gives the estimates below. Count one starting group, two
grades and two groups per step including replays, one to act and one to
grade. Live scheduling and retries may change the cost. Setup, preliminary
copies and fresh checks are separate.

| Start | Rows | Sequences | Group copies | Machine starts |
|---|---:|---:|---:|---:|
| H | 6 | 532 | 2,519 | 7,557 |
| U | 4 | 279 | 1,307 | 3,921 |

### After the first timeout

The first draw never opened. We keep the prediction, the grade and the same
number of rooms for a new draw. Check for a stall every minute. Stop with no
answer if the machine IDs stay unchanged for six minutes. Save diagnostics
and give the storage pool 72 GiB instead of 48 GiB. Replay kept up to 47
group points. Their nominal memory alone would be about 53 GiB without
sharing. We do not know whether storage mattered in the timeout.

### Written after the second draw

Everything above this line came before it. The [second draw](../docs/learned-states.md#the-same-test-with-exactly-one-writer)
passed with the predicted rows, verdicts, repairs and sequences. The kept shop took 12 more
starts than the estimate. Open runs beside it, not blind, showed a full storage pool behind
a stall of the same kind. That is the most likely cause of the first timeout, and its lost log cannot prove it.

### Four more draws

Written on 2 January 2027, while the [run](https://github.com/PDGamerSG/turning-point/actions/runs/53282795245) was
building and before it had drawn anything. All four draws so far made A the shop that kept its connection. So
we run four more, side by side, with the [prediction](../results/learned/one-writer/prediction.json), the code,
the grade and the storage of the first four. We expect the same rows and verdicts for each kind, in both orders if both are
drawn. The chance that these four are alike again is one in eight. There is no further
set. We publish all four, also a wrong answer or no answer.

Added later on the same day: all four [came out as predicted](../docs/learned-states.md#the-same-test-with-exactly-one-writer),
three of them in the other order. And there is one more draw after all, started by mistake with changed code before these had ended.
It is not in the count.
