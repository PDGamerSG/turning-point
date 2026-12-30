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
