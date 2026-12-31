# Turning Point

**Which command of your runbook can you never take back? And does the place where you rehearse it hide that from you?**

Turning Point tries every command you list in copies of a live machine, memory included, from every state these commands lead to. It tells you which ones solve the incident, which change nothing, and after which ones nothing on your list helps any more. It works in [Virtax](https://virtax.dev) copies only and never acts on the original.

## One example

Stock PostgreSQL 17. Last night's batch marked 40 of 436 orders as paid and still has to be committed. Behind it hangs a `delete from orders`. Somebody typed it into the wrong window and closed the terminal, but the server has not noticed. How do you finish the batch?

| The same instant, tried in | commit the batch | end whoever waits, then commit |
|---|---|---|
| a whole copy: memory, processes and disk | **0 of 436 orders are left**, and no listed command brings them back | **solves it** |
| a copy of the disk alone | **solves it** | **solves it** |
| machines that were never copied | **0 of 436 orders are left**, [5 of 5](https://github.com/PDGamerSG/turning-point/actions/runs/52862958078) | **solves it**, 5 of 5 |

The waiting delete exists only in memory. So a rehearsal on a copy of the disk passes, and recommends exactly the command that sets it free. [The run](https://github.com/PDGamerSG/turning-point/actions/runs/52860515954), [the incident and its limits](incidents/postgres-queue/README.md).

## Try it

- **Two minutes, nothing to install:** clone, open [`docs/view.html`](docs/view.html) in a browser, and give both copies the same command. [More for judges](JUDGES.md).
- **Your own runbook:** [a guide with a template](docs/your-own-incident.md). The first check needs only uv and Docker, and takes about a minute.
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

**One more really happened to somebody.** In 2023 a user's daily script removed a "forgotten" lock from his restic repository. The backup that held it was still running, and [his report](https://forum.restic.net/t/repository-broken-id-not-found-in-repository/6276) tells of a repository broken twice. [We rebuilt it](incidents/restic/README.md) with the same versions: a copy of the disk calls his command right, on the live machine it destroys the backup. So far this is tried in Docker only and not counted below.

Over all 25 published incidents there are 414 positions where a command is still needed. In 16 of them the disk copy's advice loses, or part of it does. **All 16 had something that existed only in memory.** Where nothing did, and every service ran, the advice was right in 29 of 29. That gives [a rule for operators](docs/when-is-a-disk-copy-enough.md), and the page says where it failed.

The solver checks itself: 84 merged positions of our own incidents were entered another way and 1,260 moves compared, 0 different. One of the runs in public software was inconclusive and shown as green; what happened, and all other results: [the evidence in full](docs/evidence.md).

**It matters for an agent, too.** We put the same silent gate in front of a small model's commands on two of these machines. With disk copies it lost 17 of 40 attempts, with whole copies 0 of 40. A readable first look did nearly as well in the one incident where we tried it. [All 378 attempts, and what they do not show](docs/agents-with-a-gate.md).

**Not known yet: does this matter for training?** We are training a small open model twice on the same conversations, with lessons from whole copies and with lessons from copies of the disk. The [exam](docs/exam-plan.md), [what each outcome would mean](docs/exam-result.md) and [its weak points](docs/exam-addendum.md) were written before any score was opened. **There is no result yet.**

## How it uses Virtax

- **A point for every new state.** Memory, processes and disk of one instant. Every command then runs in a new machine from that point. No path is replayed.
- **Copies of copies**, until no new state appears. They kept every mark down to [72 levels](results/depth.md); one more copy takes about 22 MiB.
- **The control is exact.** The same frozen disk of the same point, started without its memory.
- **Private networks with no way out**, so a command that pays or mails reaches nobody.
- **Equal states are merged**, and samples of the merges are entered the other way to see whether that was right.
- **The original is only captured.** Nothing runs in it, and it is never stopped.

All calls are in [`engine/virtax.py`](turning_point/engine/virtax.py), the solver in [`solve.py`](turning_point/solve.py). [In detail](docs/how-it-uses-virtax.md), [design](docs/design.md), [costs](docs/cost.md).

## Limits

- We or our test users, AI agents, arranged every incident, and chose the one that follows a real report. We cannot say how often real ones are of the losing kind.
- "Nothing helps any more" holds for the listed commands, and for what the incident's own state command shows. If that leaves out something that matters, a verdict can be wrong.
- These are mistakes of an operator, not faults of the software. In the example, prepared transactions are switched on (off by default), a look at the sessions shows the delete, and a backup would restore the orders.
- The audits are samples. They can find a mistake, not rule one out.
- One machine at a time. If services are stopped politely before the copy, some of this does not happen.

[All limits](docs/limits.md), [ten hard questions](docs/hard-questions.md), [what is new and what is not](docs/what-is-new.md), [two neighbours in this hackathon](docs/neighbours.md).

## Made for this hackathon

Everything in this repository was written for it. The first commit is from 30 December 2026. Virtax, PostgreSQL, Graphile Worker, Node.js, etcd, Redis, Mosquitto, Qwen3-4B and llama.cpp are the work of others and are used unchanged.

License: [Apache-2.0](LICENSE).
