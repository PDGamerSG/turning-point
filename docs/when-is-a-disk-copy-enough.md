# When is a copy of the disk enough to rehearse on?

A copy of the disk is cheaper than a copy of the whole machine, and most systems offer nothing else. When may an operator, or an agent, trust what a command does in it?

## The rule

Ask two things about the machine **as it is now**, before you rehearse:

1. **Is anything that matters only in memory?** That is, would it be gone if the power failed now, with nothing to bring it back at boot? Mostly this is *unfinished work*: a job that is running or paused, records waiting to be sent, an open transaction, a lock or a lease somebody holds, a command that waits for its turn. It can also be *finished work that was never saved*: a firewall rule added by hand, a setting changed at run time.
2. **Is any service stopped that starts at boot?**

| Answers | Rehearse on | Why |
|---|---|---|
| no, no | a copy of the disk | Nothing that matters is missing in it |
| no, yes | a copy of the disk, but stop the same services in it first | The copy starts them at boot, and then looks better than the machine |
| yes | a copy with its memory | In the copy the work looks as if it had never begun. "Do it again" then looks right |

If you cannot tell, the answer to the first question is yes.

## Tested against 25 incidents

We applied the two questions to every position of our 25 published incidents that needs no power cut to reach and where a command is still needed: 414. For each we know what the best command according to a copy of the disk alone does on the real machine. `uv run python scripts/published_numbers.py` prints this table. Celery, the failover, the three incidents by strangers and [the course of 26 labs](../incidents/others/COURSE.md) came later and are not counted. At the start of the failover the advice loses, and the danger is in memory too. In the 22 course labs with a clean answer it never lost at the start.

| The machine has | Positions | Right | Wins, but later | Says "solved" too early | No advice | Loses, or some of it loses | Not known |
|---|---|---|---|---|---|---|---|
| neither | 29 | 29 | 0 | 0 | 0 | 0 | 0 |
| only a stopped service | 234 | 30 | 100 | 102 | 2 | 0 | 0 |
| something that matters only in memory | 151 | 16 | 97 | 5 | 17 | 12 | 4 |

**Every loss is in the last row, and none is outside it.** So are the 4 "not known": the table left the next state open. We have since played them on real machines, and all 4 can still be won. Until 31 December we had counted them as losses ([correction](evidence.md#correction-of-31-december-2026)).

The rule was published on 30 December at 23:07 UTC, from 18 incidents. Five incidents in public software were solved after that ([PostgreSQL with a forgotten delete](../incidents/postgres-queue/README.md), [Graphile Worker](../incidents/graphile-worker/README.md), [etcd](../incidents/etcd/README.md)), and it held for all of them. This is weaker than it sounds: Graphile Worker was already built by then, and the etcd case already predicted. Only the two with the forgotten delete were both predicted and built afterwards. We chose all of them ourselves.

## Where the rule fails

- **Its first version was wrong for one kind of case.** Until 31 December the first question asked only for unfinished work. A reviewer named a counterexample by reasoning: a firewall block that somebody added by hand and never saved. Hours later a test user's [Redis incident](../incidents/redis/README.md) had the same thing for real. In 3 of its positions nothing is unfinished, but a setting was changed at run time. A copy of the disk starts with the old setting and says "solved", while the machine is not. No position was lost by it. The question above now covers this, and the 3 are counted in the last row.
- **It is too careful.** In 16 of the 151 positions with something in memory the copy of the disk was right all the same, and in 97 it only cost time. In `held_lock-0` and `postgres-batch-dead`, for example, a forgotten session is all that is in memory. The import itself is dead, so running it again is right. The rule sends you to the dearer copy without need.
- **The middle row is a repair we have not tested.** That the copy misleads because it starts what was stopped, we saw in the tables. That stopping the same services in it first is enough, we have not tried.
- **It needs an honest answer to the first question.** We read it from a command that prints all that can still matter. In a real system somebody has to know that. For Graphile Worker, for example, we had to decide that an order the partner is still working on counts. Work that nobody knows of makes the rule say "safe" when it is not.
- **29 is a small number.** The first row has few positions, and all are from incidents we wrote or arranged.
- **It is about plain copies of the disk.** If the services are stopped politely before the copy, some of the unfinished work is finished or written down by that ([follow-up question 2](follow-up.md)).

## What others report

This fits what others measured, on other tasks. The authors of [Crab](https://arxiv.org/abs/2604.28138) crashed agents once per task: chat and files were always enough on SWE-bench, where the work is in files. On Terminal-Bench, where programs keep running, they were enough in 28% and 42% of the runs of two agents. [SPROUT](https://arxiv.org/abs/2610.14405) saves only files and forbids background processes, which makes the first answer "no" by design. Public reports of the mistake itself are collected in [real-incidents.md](real-incidents.md).
