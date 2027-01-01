# Trying to disprove a learned table

## Predictions before the run

Use seeds 0 through 19,999 and try each machine with zero, one and two extra states.
Generate small deterministic graphs. Some have a visible lamp, some show just the grade,
and some need a particular sequence before the grade can change. Include cuts in every alphabet.
Count only reachable states with different observable futures.

I expect no wrong verdict, observation or shortest repair inside the assumed bound.
I expect wrong verdicts outside it at all three settings. Count refusals separately.
For cost, try giving each row only the witnesses it needs against other rows.
I expect at least a quarter fewer machine starts across these same trials.
Keep the change only if the saving reaches that threshold with the same condition and repeats.

## How to repeat the check

Run `uv run python scripts/learn_referee.py --workers 3`. The original suite with
the same seeds is at commit `ebd8879`. Each worker runs at low priority. The referee
uses the real observation tree, learner, table and verdicts. It replaces the guest
operations with in-memory points and runs each batch in order. Each move costs one
machine and each grade costs another. All repeats start at the same armed point.
The referee checks that each nonempty word has grades from at least two different
first moves. Separate tests exercise concurrent rooms, failures and interruptions.

Each graph has two to seven nodes, one to three commands and a cut. Some nodes
may be unreachable. The referee first groups nodes by their grade and lamp.
It splits each group until its members agree on the group reached by every input.
It counts reachable groups to decide whether the bound holds for that run.

The referee follows the graph and table together from their starts. At every
reachable pair it checks the observation, the future of the row's access path,
the shortest repair and every command verdict. Its own search for a repair uses
only commands. Reaching the same pair again cannot change any later answer.
It also replays each pair's witness in the original graph.

The final run also checked the grade log itself. For each proposed table that
passed, the referee rebuilt the required paths through the last layer. It checked
that all had grades, that the final table agreed with even the oldest observations,
and that each last step had a tested way to tell its predicted row from each rival.
It did this without calling the learner's test generator.

## Results

There were no refusals. A wrong trial has at least one wrong command verdict
at a reachable pair. A seed counts once per setting. The bound depends on how
many rows the learner found, so the two suites can put a seed on different sides.

| Suite | Extra | Inside | Wrong inside | Outside | Wrong outside | Machine starts |
|---|---:|---:|---:|---:|---:|---:|
| W | 0 | 7,226 | 0 | 12,774 | 12,504 | 530,412 |
| W | 1 | 17,898 | 0 | 2,102 | 2,086 | 8,321,708 |
| W | 2 | 18,728 | 0 | 1,272 | 1,272 | 27,117,920 |
| Wp | 0 | 7,226 | 0 | 12,774 | 12,504 | 530,412 |
| Wp | 1 | 17,872 | 0 | 2,128 | 2,111 | 5,965,280 |
| Wp | 2 | 18,726 | 0 | 1,274 | 1,274 | 19,473,312 |

The original W suite agreed on 336,639 command verdicts inside its bound.
Wp agreed on 336,386 inside its bound. Neither missed an observation or a shortest
repair there. Outside the bound the number of wrong trials rose from 15,862 to
15,889. A counter that first pays off one step beyond the tests can fool either suite.

The cost fell from 35,970,040 to 25,969,004 starts, a saving of 27.8% overall.
Individual machines can save less or nothing. These counts do not measure elapsed
time. Checking a restored copy now takes an extra reading before a command or grade.

With the real scheduler and fake guests replaying the recorded queue tables at
`extra = 1`, all 112 command verdicts and 16 shortest repairs agreed. Live with
counts took 2,063 starts instead of 2,707. Live with grades alone took 2,447
instead of 4,151. Dead took 1,327 instead of 1,631 in each view. The batch
recording stops at the duplicate booking. It cannot check every later transition.

## Why the smaller suite keeps the condition

Suppose every command and cut has a deterministic effect and copies preserve it.
Count states by their observable futures. Let the learner have `n` rows and the
machine at most `n + extra` reachable states.

1. Each row has an access path. The observed witnesses tell all pairs of these
   paths apart. They therefore reach at least `n` different machine states.
2. Call an access path followed by up to `extra` inputs an inner path. These paths
   reach every machine state. A shortest route from the set of access states to
   any other state visits only new states after leaving that set. There are at
   most `extra` of them.
3. Each inner path gets all witnesses and every single input. For one more input
   the suite checks the resulting observation and enough suffixes to tell its
   predicted row from every other row. These suffixes are witnesses or single
   inputs. The tests check every prefix too. Thus the same suffix is available
   on every inner path.
4. If a path in either layer and an inner path reach the same machine state, they
   must predict the same row. Otherwise the two tests of a distinguishing suffix
   would give different answers from the same state. This defines a row for every
   machine state. It preserves observations and, by the extra step, every edge.
   Following any sequence from the start now gives the same observations. Since
   witnesses distinguish the rows, equality of rows also means equality of
   observable futures in both directions.

A mismatch stops the current suite. Before accepting another table the learner
checks every old observation against it and builds a fresh suite for that table.
Only an observed disagreement on a common suffix can rule out a target. During
refinement, replacing the first prefix that changes the answer exposes just such
a suffix. The random runs check the implementation. They cannot establish the
state bound for a real incident.
