# When two machines look the same

In [queue dead](../incidents/postgres-queue/README.md), PostgreSQL has 436 orders and none
show as paid. Roll back the prepared transaction. There are still 436 orders and none
show as paid. The repair check fails both times.

If we describe the machine by those counts, the old solver can say **NO EFFECT**.
In a simulation using the [recorded table](../results/incidents/postgres-queue-dead.json),
the default audit missed the mistake in 69 of 100 seeds. The right verdict is **DANGER**.
Before rollback, committing the batch pays 40 orders and solves the incident.
After rollback, no listed command can do that.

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
The final test combines ways into rows, short sequences of inputs and witnesses.
Tests with the same beginning share a saved point. A mismatch can reveal a missing
row. The learner repeats differences from fresh copies, including the way there.
Conflicting repeats, persistent failures or unfinished rows mean no certificate.

Working backwards from rows that pass gives the shortest repair.
A power cut can reveal a difference. It never counts as a repair step.

## What a certificate means

**If the machine is deterministic under the listed commands and the power cut,
and has at most `extra` more distinguishable states than the learner found,
then a certified table gives the right answer for every sequence of those inputs.**

Testing cannot prove that bound. A counter that matters only on the hundredth try
can hide from short tests. Repeats can expose a race but cannot prove determinism.
A larger `extra` can make the tests grow exponentially. The table says nothing about
unlisted repairs or damage that neither the observations nor the grade can reveal.

## Public runs

[Predictions](../incidents/LEARNED-PREDICTION.md) came first. A refusal is never a hit.

| Incident | States and machines | Comparison and certificate |
|---|---|---|
| Queue dead, counts and grade | RESULTS | RESULTS |
| Queue dead, grade alone | RESULTS | RESULTS |
| Queue live, counts and grade | RESULTS | RESULTS |
| Queue live, grade alone | RESULTS | RESULTS |
| Batch live, booked lines | RESULTS | RESULTS |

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
