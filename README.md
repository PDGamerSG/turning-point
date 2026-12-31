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

**Would a look at the live machine not do?** Here, yes: the full list of sessions shows the delete. Two published queries for who blocks whom [come back empty](docs/blocking-queries.md). In five of our seven live incidents in public software with work at risk in memory a standard command shows it, in two it only hints ([our grading](docs/would-a-look-do.md)); the [first three commands](docs/first-three-commands.md) show it in three. So look first. The tool shows what the command causes, and catches the disk rehearsal that wrongly passes. It earns its cost where a rehearsal happens anyway.

## Try it

- **Two minutes, nothing to install:** clone, open [`docs/view.html`](docs/view.html) in a browser, and give both copies the same command. [More for judges](JUDGES.md).
- **Your own runbook:** [a guide](docs/your-own-incident.md). Two AI agents described a machine in about 10 minutes; people need longer. The first check needs only uv and Docker.
- **On real Virtax, without a server:** fork, open Actions, allow workflows, run **try**. About five minutes, no keys. [All ways to run it](docs/running-it.md).

## What we found

In software that is not ours, on incidents that we or test users arranged. **The test users were AI agents**, not people:

| | A copy of the disk recommends | On the live machine |
|---|---|---|
| [PostgreSQL, a forgotten delete](incidents/postgres-queue/README.md) | commit the batch | **every order is lost** |
| [Graphile Worker, a locked job](incidents/graphile-worker/README.md) | force-unlock the worker | **the partner gets the order twice** |
| [Mosquitto, a new password](incidents/mosquitto/README.md), by a test user | send the orders again | **every order is booked twice** |
| [Redis, every write refused](incidents/redis/README.md), by a test user | nothing; it looks healthy, and 36 orders are gone | a restart loses them, two other commands save all |
| [etcd, out of space](incidents/etcd/README.md) | compact or disarm | the same: **the disk copy is right** |

**One follows a user's report.** In 2023 a script removed all locks of a restic repository, and it broke. [The user concluded](https://forum.restic.net/t/repository-broken-id-not-found-in-repository/6276) that a backup was still running. [Our rebuild](incidents/restic/README.md): right in a copy of the disk, on 5 of 5 live machines it ruined the running backup. The loss is final only because we delete the source. Its full map failed our audit three times ([the clock](docs/what-a-copy-changes.md)); we do not trust it.

25 published incidents have 414 positions where a command is still needed. In 16 of them the disk copy's advice loses, or part of it does. **All 16 had something that existed only in memory.** Where nothing did, and every service ran, the advice was right in 29 of 29. This gives [a rule](docs/when-is-a-disk-copy-enough.md).

The solver checks itself: 1,260 moves compared, 0 different. [All evidence](docs/evidence.md).

**An agent's commands, rehearsed first.** One small model, two arranged incidents. Unchecked, it lost 22 of 40 attempts, with a silent check in disk copies 17 (28 when the check spoke), in whole copies 0, but 16 stayed unsolved. A readable look nearly sufficed in one. [All attempts](docs/agents-with-a-gate.md).

**Does this matter for training? In our exam, yes.** On 168 problems written by us, the student taught by whole copies passed **152 against 102 of 168** (p < 0.001); untrained, 52. A student learns what its copies teach, errors included: taught by disk copies, it did live work again in 43 of 60 live problems, against 5. **The gain is on the kinds it practised.** On new kinds we found no clear difference. A rule that never looks passes 144; 152 is not clearly better. [All scores](docs/evidence.md#the-exam).

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/exam-dark.svg"><img src="docs/exam-light.svg" alt="Lessons' kinds: 95, 48, 19 of 96. New kinds: 57, 54, 33 of 72."></picture>

## How it uses Virtax

- **A point for every new state.** Memory, processes and disk of one instant. Every command then runs in a new machine from that point.
- **Copies of copies**, until no new state appears. They held to [72 levels](results/depth.md); one more takes about 22 MiB.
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

All written for it, from 30 December 2026. Virtax, PostgreSQL, Graphile Worker, Node.js, etcd, Redis, Mosquitto, restic, rest-server, Qwen3-4B and llama.cpp are others' work, used unchanged.

License: [Apache-2.0](LICENSE).
