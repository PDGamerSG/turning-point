# Turning Point

**Which command of your runbook can you never take back? And does the place where you rehearse it hide that from you?**

It tries every command you list in copies of a live machine, memory included, from every state they lead to. It tells you which ones solve the incident, and after which ones nothing on your list helps any more. It works in [Virtax](https://virtax.dev) copies and never acts on the original.

## One example

Stock PostgreSQL 17. Last night's batch marked 40 of 436 orders as paid and still has to be committed. Behind it hangs a `delete from orders`. Somebody typed it into the wrong window and closed the terminal, but the server has not noticed. How do you finish the batch?

| The same instant, tried in | commit the batch | end whoever waits, then commit |
|---|---|---|
| a whole copy: memory, processes and disk | **0 of 436 orders are left**, and no listed command brings them back | **solves it** |
| a copy of the disk alone | **solves it** | **solves it** |
| machines that were never copied | **0 of 436 orders are left**, [5 of 5](https://github.com/PDGamerSG/turning-point/actions/runs/52862958078) | **solves it**, 5 of 5 |

The waiting delete exists only in memory. So a rehearsal on a copy of the disk passes, and recommends exactly the command that sets it free. [The run](https://github.com/PDGamerSG/turning-point/actions/runs/52860515954), [the incident](incidents/postgres-queue/README.md).

**Would a look at the live machine not do?** Here, yes: the full list of sessions shows the delete. Two published queries for who blocks whom [come back empty](docs/blocking-queries.md). In five of our seven live incidents in public software with work at risk in memory a standard command shows it, in two it only hints ([our grading](docs/would-a-look-do.md)); the [first three commands](docs/first-three-commands.md) show it in three. So look first. The tool shows what a command causes.

## Try it

- **Two minutes, nothing to install:** clone, open [`docs/view.html`](docs/view.html), and give both copies the same command. [More for judges](JUDGES.md). [Website](https://turning-point.pallabdas.me).
- **Your own runbook:** [a guide](docs/your-own-incident.md). The first check needs only Docker.
- **On real Virtax, without a server:** fork, open Actions, allow workflows, run **try**. [All ways to run it](docs/running-it.md).

## What we found

In software that is not ours, on incidents that we or test users arranged. **The test users were AI agents**, not people:

| | A copy of the disk recommends | On the live machine |
|---|---|---|
| [PostgreSQL, a forgotten delete](incidents/postgres-queue/README.md) | commit the batch | **every order is lost** |
| [PostgreSQL on two servers and a shop, a failover](incidents/failover/README.md) | promote the standby | **three confirmed orders are on the wrong server** |
| [Celery, three machines, stuck workers](incidents/celery/README.md) | nothing; it has already paid | restart all: **9,000 euros are paid by mistake** |
| [Graphile Worker, a locked job](incidents/graphile-worker/README.md) | force-unlock the worker | **the partner gets the order twice** |
| [Mosquitto, a new password](incidents/mosquitto/README.md), by a test user | send the orders again | **every order is booked twice** |
| [Redis, every write refused](incidents/redis/README.md), by a test user | nothing; it looks healthy, and 36 orders are gone | a restart loses them, two other commands save all |
| [etcd, out of space](incidents/etcd/README.md) | compact or disarm | the same: **the disk copy is right** |

One more is [rebuilt from a user's report](incidents/restic/README.md) of a broken restic repository. The page says which part of the result we do not trust.

25 published incidents have 414 positions where a command is still needed. In 12 of them the disk copy's advice loses, or part of it does. In 4 more we do not know ([corrected](docs/evidence.md#correction-of-31-december-2026)): it leads to a state we left open, and on paper all 4 can still be won. **All 16 had something that existed only in memory.** Where nothing did, and every service ran, the advice was right in 29 of 29. This gives [a rule](docs/when-is-a-disk-copy-enough.md).

The solver checks itself: it repeated 1,260 of its steps on another path, and all ended the same. [All evidence](docs/evidence.md).

**It matters for an AI agent too.** We let a small model repair two of these machines, 40 attempts each way. When its commands were first tried in whole copies, no attempt ended in a loss, though 16 stayed unsolved. When they were tried in disk copies, or not at all, about half or more did. [All attempts](docs/agents-with-a-gate.md).

**And for training.** We taught the same small model twice from the same conversations. The only difference: whether the teacher's copies had kept the memory. Then both sat an exam of 168 problems by us: **152 against 102** passed (p < 0.001); untrained, 52. [Trained again](docs/follow-up.md#3-does-the-result-repeat): 144 against 91. Taught by disk copies, the model restarted work that was still running in 43 of 60 problems, against 5. **The gain is on the kinds of problem it had practised.** On new kinds: no clear difference, and a rule that never looks passes 144 too. [All scores](docs/evidence.md#the-exam).

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/exam-dark.svg"><img src="docs/exam-light.svg" alt="Lessons' kinds: 95, 48, 19 of 96. New kinds: 57, 54, 33 of 72."></picture>

## How it uses Virtax

- **A point for every new state.** Memory, processes and disk of one instant. Every command then runs in a new machine from that point.
- **Copies of copies**, until no new state appears. They held to [72 levels](results/depth.md).
- **The control is exact.** The same frozen disk, started without its memory.
- **Private networks with no way out**, so a command that pays or mails reaches nobody.
- **Equal states are merged**, and samples are checked.
- **The original is only captured,** never stopped.

All calls are in [`engine/virtax.py`](turning_point/engine/virtax.py), the solver in [`solve.py`](turning_point/solve.py). [In detail](docs/how-it-uses-virtax.md), [design](docs/design.md), [costs](docs/cost.md).

## Limits

- We or our test users, AI agents, arranged every incident. We cannot say how often real ones are of the losing kind.
- "Nothing helps any more" holds for the listed commands, and for what the incident's own state command shows. If that leaves something out, a verdict can be wrong.
- These are operators' mistakes, not faults of the software. In the example, prepared transactions are on (off by default); a backup helps.
- **Whole copies misled us in one incident:** a copy has a new name, and restic decides by it. The disk copy was right. No other incident [reads the name](docs/what-a-copy-changes.md).

[All limits](docs/limits.md), [hard questions](docs/hard-questions.md), [what is new](docs/what-is-new.md), [neighbours](docs/neighbours.md).

## Made for this hackathon

All written for it, from 30 December 2026. Virtax, PostgreSQL, Graphile Worker, Node.js, etcd, Redis, Mosquitto, restic, rest-server, Qwen3-4B and llama.cpp are others' work.

License: [Apache-2.0](LICENSE).
