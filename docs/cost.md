# What a solved incident costs

From logs of runs that were made anyway, on free GitHub runners (4 processors, 16 GB), Virtax 0.1.28. "Machines" counts every copy: for commands, grading and audits. The time is that of the solver, without installing Virtax and building the room (a few minutes for each job).

| Kind | Incidents | Machines for one (median) | Time for one (median, range) | Machines an hour on one runner |
|---|---|---|---|---|
| `wrong_config` | 24 | 211 | 92 s (72 to 122) | 8,100 |
| `export_job` | 24 | 233 | 127 s (90 to 168) | 6,500 |
| `unsent_buffer` | 24 | 512 | 243 s (202 to 288) | 7,600 |
| `held_lock` | 24 | 2,175 | 26 min (17 to 32) | 5,100 |

All 96 practice incidents together: **75,132 machines in 13.4 hours of runner time**, about 0.6 s for each machine, with 8 at once. Source: [this run](https://github.com/PDGamerSG/turning-point/actions/runs/52835456779), line "machines in ... s" of each job.

The student's own attempts ran in the same jobs after the solving, and are not in these times.

What sets the cost is the number of different states times the number of commands, not the number of sequences. `held_lock` has 96 states and is ten times as dear as `wrong_config` with 12.

## Do more copies at once make it faster?

A little. The same two incidents, `unsent_buffer` 0 and 1, solved with another number of copies at once, twice each, on free runners with 4 processors (31 December 2026). Time for the first of them, 492 machines:

| Copies at once | Run 1 | Run 2 |
|---|---|---|
| 4 | 317 s | 260 s |
| 8 | 289 s | 253 s |
| 12 | 215 s | 249 s |
| 20 | 223 s | 307 s |
| 32 | 192 s | 211 s |

Eight times as many copies saved about a third. Two runs with the same setting differ by up to 84 s, so the order of the middle rows means nothing. Memory was not the limit; with 4 processors, more copies mostly wait for each other. What would help is a machine with more processors, or several runners side by side, which is how the 96 incidents were solved. How many copies fit at all, and what stops them: [results/depth.md](../results/depth.md#what-limits-the-number-of-copies).
