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
