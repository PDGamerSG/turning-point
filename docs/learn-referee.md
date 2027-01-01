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
