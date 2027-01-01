# What is different in a whole copy

A whole copy has the memory, the processes and the disk of the original. It is still a machine of its own. Read on 31 December 2026, after a run of the [restic incident](../incidents/restic/README.md) gave an answer that did not fit.

| Property | In a copy | How we know |
|---|---|---|
| name of the machine | **new**. It is the name that Virtax gives the copy | [Virtax: fork](https://docs.virtax.dev/build/fork.md) |
| IP and hardware address | **new** | [Virtax: points](https://docs.virtax.dev/concepts/points) |
| wall clock | **set anew** at the start, so it jumps forward by the age of the point | the same |
| random numbers of the kernel | **new** since 0.1.27 | the same |
| random numbers inside a program | the same in every copy, so two copies can draw the same "random" value | [Virtax: fork](https://docs.virtax.dev/build/fork.md) |
| `/etc/machine-id`, names of disks | the same | the same |
| connections to the outside | still in memory, but nobody is at the other end. Our copies have no way out at all | the same; [`engine/virtax.py`](../turning_point/engine/virtax.py) |
| connections inside the machine, over 127.0.0.1 | they go on | not documented. We saw it: the open connection from Graphile Worker to its partner is there in a whole copy ([output](../results/looks/graphile-worker-live.json)) |
| process numbers | the same | not documented. We rely on it: sessions are ended by their number |
| uptime | goes on from the point: 24 seconds in each copy, however old the point was | not documented, [measured](../results/restic/clock.txt) |
| boot id | not known | not documented, and we did not look |

## Who reads one of these

We searched all scripts, state scripts and commands of our incidents.

- **The name of the machine:** only restic. It writes the name into each lock and compares it to decide whether the owner can still be alive.
- **Addresses:** in the incidents on one machine everything talks over 127.0.0.1. The failover and Celery span three machines, which talk over a network that keeps its addresses in every copy. Nobody else reads a machine's own address.
- **The clock:** Graphile Worker asks whether a job is due (`run_at <= now()`), and gives up a lock after 4 hours. Redis has rules like "after 3,600 seconds if something changed", and Mosquitto saves every 30 minutes. Most of our copies are opened within minutes of their point. Our audit opens the first point again at the end: after 2 to 5 minutes in most incidents, after about 30 in the live restic incident and in Graphile Worker. In restic that was too late (see below). In Graphile Worker the audits were clean.
- **Random numbers:** the etcd incident writes random filling. Its content does not matter.

## It misled us once

In the dead twin of the restic incident the backup was killed and its lock stayed. The documented command `unlock` removes such a lock, if the machine's name in it is its own and the process is gone.

| The same command, `unlock` | Name of the machine | What it did |
|---|---|---|
| the original | `backup` | removed the lock |
| a copy of the disk, which names itself when it boots | `backup` | removed the lock |
| **a whole copy** | `mch_6f2084e975056de65f6c` | **nothing** |

So the whole copy said "no effect" about a command that solves the incident ([run](https://github.com/PDGamerSG/turning-point/actions/runs/52905444648), [output](../results/restic-names.json)). **Here the copy of the disk was right and ours was wrong.** Our audit did not find it: it compares copies with copies, and they all had a wrong name. The prediction, written before, did. On three machines that were never copied the command solved the incident three times.

**The repair, and what we expect of it.** Written on 31 December 2026, 10:53 Indian time, before it was run: an incident can ask for `same_name = true`, and then every whole copy is called as its original was, right after it starts. We run both restic incidents once with it. We expect that `unlock` is SAFE in the dead twin and still without effect in the live one. The live incident also failed its audit in two runs, with 4 commands that ended differently on the other path. We do not expect the name to repair that. The four commands without effect are repeated in the audit, and we think that the running backup ends by itself meanwhile. The audit now says what differed, so this run will show it. The wrong result stays published either way. (A first [try](https://github.com/PDGamerSG/turning-point/actions/runs/52908296727) gave no answer at all: it asked a paused machine for its name. Repaired at 10:59, the expectation is unchanged.)

**The result** ([run](https://github.com/PDGamerSG/turning-point/actions/runs/52908916324), [outputs](../results/restic)):

- **Dead twin: as expected.** With the original's name the whole copies say that `unlock` solves it, as the original does. The audit found no difference. This is one run. The first, wrong answer stays above.
- **Live twin: the audit failed again.** The table called `unlock` ineffective. It was made before the solver [left disputed positions open](design.md#the-audits). We thought that the backup reaches its end while the commands are repeated. In all four repeats it had given up: no longer running, its lock gone, the fourth day not saved. The next section says why.

## And a second time: the clock

restic looks at the clock every second. If more than 22.5 minutes have passed since it last renewed its lock, it gives the backup up ([`lock.go`](https://github.com/restic/restic/blob/v0.15.2/cmd/restic/lock.go), lines 75 and 151). A copy gets the time of today. So for the backup in a copy of a point that is 30 minutes old, 30 minutes pass in an instant. Our audit opens the first point once more at the very end, and in the live restic incident that is about 30 minutes later.

We tested it with copies of one point and gave no restic command in them. The expectation was committed before ([run](https://github.com/PDGamerSG/turning-point/actions/runs/52915952373), [log](../results/restic/clock.txt)):

| Copy of the same point | The backup |
|---|---|
| opened at once | saved the day |
| opened at once, clock set 25 minutes forward | **gave up within 5 seconds:** "failed to refresh lock in time" |
| opened after 15 minutes | saved the day |
| opened after 20 minutes | **gave up** after about 2 minutes |
| opened after 24 minutes | **gave up within 5 seconds** |

So the cause is the clock. That our three failed audits had the same cause fits their time and their end, but they did not print this message, so it is a conclusion. The verdicts of that map come from copies opened soon after their point. Its audit failed all the same, and we still do not trust the map.

**For you:** open a point within minutes, or set the clock back in the copy, if your software counts time.

**The repair, in Virtax itself.** Setting the clock back in a copy comes too late: a program may already have looked. So we wrote [a small patch to Virtax](../virtax-patch/README.md) with which a copy can keep the clock of its point. With it, the backup in a copy that is 24 minutes old saves the day. Without it, on the same worker, it gives up.

**It is not only restic.** Two PostgreSQL servers end a healthy replication connection in every copy that is older than 60 seconds. [Our audit found that](../incidents/failover/README.md#solved-to-the-end-and-what-the-audit-found) when it refused a result.

## What the machines that were never copied prove about it

[55 machines](https://github.com/PDGamerSG/turning-point/actions/runs/52862958078) on 11 routes of the forgotten delete, Graphile Worker and etcd ended as the tables say. On these routes a new name, address and clock made no difference. They do not cover Redis, Mosquitto, the other PostgreSQL incidents, or a command that the tables call without effect. In our own kinds of problem whole copies ranked two rival commands as the machine that was never copied, [120 of 120](../results/README.md).

## Another difference, in the trials with an agent

There the machine stands still while the model thinks. That matters where something goes on by itself. In the [fourth trial](agents-with-a-gate.md) it did, and we changed the plan for it. We went back to the 22, 17 and 0 of 40 lost attempts of the third trial. In PostgreSQL everything waits for a lock and nothing moves by itself. In Mosquitto the warehouse needs about half a second to fetch what the broker has released, so an agent could look too early and send again. That did not happen: in 4 of the 22 losses without a gate the orders had been released before they were sent again, and in all four the agent gave no command in between. In the 17 and the 0 there is no such case. So standing still did not help or harm one of the arms there, as far as the records show.
