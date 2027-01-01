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
