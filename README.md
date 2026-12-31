# Turning Point

**Which command of your runbook can you never take back? And does the place where you rehearse it hide that from you?**

It tries every command you list in copies of a live machine, memory included, from every state they lead to. It tells you which ones solve the incident, and after which ones nothing on your list helps any more. It works in [Virtax](https://virtax.dev) copies only and never acts on the original.

## One example

Stock PostgreSQL 17. Last night's batch marked 40 of 436 orders as paid and still has to be committed. Behind it hangs a `delete from orders`. Somebody typed it into the wrong window and closed the terminal, but the server has not noticed. How do you finish the batch?

| The same instant, tried in | commit the batch | end whoever waits, then commit |
|---|---|---|
| a whole copy: memory, processes and disk | **0 of 436 orders are left**, and no listed command brings them back | **solves it** |
| a copy of the disk alone | **solves it** | **solves it** |
| machines that were never copied | **0 of 436 orders are left**, [5 of 5](https://github.com/PDGamerSG/turning-point/actions/runs/52862958078) | **solves it**, 5 of 5 |

The waiting delete exists only in memory. So a rehearsal on a copy of the disk passes, and recommends exactly the command that sets it free. [The run](https://github.com/PDGamerSG/turning-point/actions/runs/52860515954), [the incident](incidents/postgres-queue/README.md).

**Would a look at the live machine not do?** Here, yes: the full list of sessions shows the delete. The usual query for who blocks whom [comes back empty](docs/blocking-queries.md). In five of our seven live incidents in public software with work at risk in memory a standard command shows it, in two it only hints ([our grading](docs/would-a-look-do.md)). So look first. The tool shows what the command causes, and catches the disk rehearsal that wrongly passes. It earns its cost where a rehearsal happens anyway.

## Try it

- **Two minutes, nothing to install:** clone, open [`docs/view.html`](docs/view.html) in a browser, and give both copies the same command. [More for judges](JUDGES.md).
- **Your own runbook:** [a guide](docs/your-own-incident.md). Two AI agents described a machine in about 10 minutes and 100 lines; a person needs longer. The first check needs only uv and Docker.
- **On real Virtax, without a server:** fork, open Actions, allow workflows, choose **try**, press **Run workflow**. About five minutes, no keys. [All ways to run it](docs/running-it.md).

## What we found

In software that is not ours, on incidents that we arranged, or test users. **The test users were AI agents** that knew nothing of the project, not people:

| | A copy of the disk recommends | On the live machine |
|---|---|---|
| [PostgreSQL, a forgotten delete](incidents/postgres-queue/README.md) | commit the batch | **every order is lost** |
| [Graphile Worker, a locked job](incidents/graphile-worker/README.md) | force-unlock the worker | **the partner gets the order twice** |
| [Mosquitto, a new password](incidents/mosquitto/README.md), by a test user | send the orders again | **every order is booked twice** |
| [Redis, every write refused](incidents/redis/README.md), by a test user | nothing; it looks healthy, and 36 orders are gone | a restart loses them, two other commands save all |
| [etcd, out of space](incidents/etcd/README.md) | compact or disarm | the same: **the disk copy is right** |

**One more follows a user's report.** In 2023 a script removed all locks of a restic repository, and it broke. [The user concluded](https://forum.restic.net/t/repository-broken-id-not-found-in-repository/6276) that a backup was still running. [Our rebuild](incidents/restic/README.md): right in a copy of the disk, on 5 of 5 live machines it ruined the running backup. The loss is final only by our rule that the source is then deleted. We do not trust its full map yet.

Over all 25 published incidents there are 414 positions where a command is still needed. In 16 of them the disk copy's advice loses, or part of it does. **All 16 had something that existed only in memory.** Where nothing did, and every service ran, the advice was right in 29 of 29. That gives [a rule for operators](docs/when-is-a-disk-copy-enough.md).

The solver checks itself: 84 merged positions were entered another way and 1,260 moves compared, 0 different. [The evidence, a wrongly green run included](docs/evidence.md).

**It matters for an agent, too.** One small model, two arranged incidents, its commands rehearsed first. Without that it lost 22 of 40 attempts, with disk copies 17, with whole copies 0, but 16 of those stayed unsolved. A readable first look did nearly as well in one. [All attempts, and their limits](docs/agents-with-a-gate.md).

**Not known yet: does this matter for training?** We are training a small open model twice on the same conversations, with lessons from whole copies and with lessons from copies of the disk. The [exam](docs/exam-plan.md), [what each outcome would mean](docs/exam-result.md) and [its weak points](docs/exam-addendum.md) were written before any score was opened. **There is no result yet.**

## How it uses Virtax

- **A point for every new state.** Memory, processes and disk of one instant. Every command then runs in a new machine from that point. No path is replayed.
- **Copies of copies**, until no new state appears. They held to [72 levels](results/depth.md); one more takes about 22 MiB.
- **The control is exact.** The same frozen disk of the same point, started without its memory.
- **Private networks with no way out**, so a command that pays or mails reaches nobody.
- **Equal states are merged**, and samples are checked.
- **The original is only captured,** never stopped.

All calls are in [`engine/virtax.py`](turning_point/engine/virtax.py), the solver in [`solve.py`](turning_point/solve.py). [In detail](docs/how-it-uses-virtax.md), [design](docs/design.md), [costs](docs/cost.md).

## Limits

- We or our test users, AI agents, arranged every incident. We cannot say how often real ones are of the losing kind.
- "Nothing helps any more" holds for the listed commands, and for what the incident's own state command shows. If that leaves something out, a verdict can be wrong.
- These are operators' mistakes, not faults of the software. In the example, prepared transactions are switched on (off by default), and a backup would restore the orders.
- The audits are samples.
- **A whole copy misled us in one incident:** Virtax gives each copy a new name, and restic decides by that name. The copy of the disk was right there. No other incident here [reads the name](docs/what-a-copy-changes.md).
- One machine at a time.

[All limits](docs/limits.md), [hard questions](docs/hard-questions.md), [what is new](docs/what-is-new.md), [neighbours](docs/neighbours.md).

## Made for this hackathon

Everything in this repository was written for it. The first commit is from 30 December 2026. Virtax, PostgreSQL, Graphile Worker, Node.js, etcd, Redis, Mosquitto, restic, rest-server, Qwen3-4B and llama.cpp are the work of others and are used unchanged.

License: [Apache-2.0](LICENSE).
