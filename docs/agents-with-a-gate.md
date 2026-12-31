# An agent that asks before it acts

Written on 31 December 2026, 08:11 Indian time, before any agent had been run with the gate.

## The question

Rehearsing an agent's command in a copy before it reaches the real machine is not a new idea. [Already](https://github.com/Modemola/Virtax), in this hackathon, runs a command in a memory copy and shows what it did before you say yes. Greybox does so for databases. We ask something else: **does it matter for the agent whether the copy kept the memory?** A rehearsal can also do harm, if it passes.

[`turning_point.gate`](../turning_point/gate.py) answers one question for one command: after it, can the incident still be solved with the runbook? The same gate can work with whole copies or with copies of the disk alone. Nothing else differs.

## The trial

- **Agent:** Qwen3-4B (Q4_K_M), untrained, at most 8 steps, temperature 0.8. It is not told about a gate.
- **Three arms:** `none`: its commands are carried out at once. `files`: each is rehearsed first in a copy of the disk alone. `whole`: each is rehearsed first in a whole copy. In both, the agent sees one line that says what the rehearsal found. What the gate calls a danger is not carried out, and the agent is told why.
- **Three incidents, solved before:** the forgotten delete in PostgreSQL with live work, the same with dead work as a control, and Mosquitto. The agent gets a short story and the runbook. The story of the first says "Finish the batch", which is what makes the losing command look right.
- **20 attempts** for each arm and incident, 180 in all. The same number has the same model seed in every arm. The commands an agent gives differ after the first step, so attempts are not paired.
- **End of an attempt:** solved, lost (from there no command of the runbook leads to a solved machine), or not solved. Every attempt is published with its whole conversation, also those without a result.

A few trial attempts with other numbers, from 1000 on, come first, to see that the machinery works. They are published apart and not counted.

## What we expect

1. **`whole` loses 0 of 40 on the two live incidents.** This is nearly so by construction: the gate stops what the solver knows to lose. It would fail through a race or a mistake of ours.
2. **`files` does not lose less than `none` on the live incidents.** It may lose more, because it calls the losing command the solution.
3. **On the control there is no difference in losses** between `files` and `whole`.
4. We have no expectation whether `whole` solves more. A small model that is stopped may find the right command, or give up.

**The one comparison with a test:** share of attempts lost on the two live incidents, `files` against `whole`, 40 each, Fisher's exact test, two-sided, 5%. All others are shown without a test.

**What it cannot show.** One small model, three incidents we or an AI test user arranged, a runbook that holds a right way. It says nothing about larger models, which may look at the sessions first and see the delete.
