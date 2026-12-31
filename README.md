# Turning Point

**Which command of your runbook can you never take back? And does the place where you rehearse it hide that from you?**

It tries every command you list in copies of live machines, memory included, from every state they lead to. It tells you which ones solve the incident, and after which ones nothing on your list helps. It works in [Virtax](https://virtax.dev) copies and never acts on the original.

## One example

Stock PostgreSQL 17. Last night's batch marked 40 of 436 orders as paid and still has to be committed. Behind it hangs a `delete from orders`. Somebody typed it into the wrong window and closed the terminal, but the server has not noticed. How do you finish the batch?

| The same instant, tried in | commit the batch | end whoever waits, then commit |
|---|---|---|
| a whole copy: memory, processes and disk | **0 of 436 orders are left**, and no listed command brings them back | **solves it** |
| a copy of the disk alone | **solves it** | **solves it** |
| machines that were never copied | **0 of 436 orders are left**, [5 of 5](https://github.com/PDGamerSG/turning-point/actions/runs/52862958078) | **solves it**, 5 of 5 |

The waiting delete exists only in memory. So a rehearsal on a copy of the disk passes, and recommends exactly the command that sets it free. [The run](https://github.com/PDGamerSG/turning-point/actions/runs/52860515954), [the incident](incidents/postgres-queue/README.md).

## When the danger is between two machines

Stock PostgreSQL on a primary and a standby, and a shop on a third machine. A firewall refuses every new connection to the primary, and the runbook says: promote the standby. Copies of the three disks agree. Live, three confirmed orders end up on the wrong server, because the shop still holds one old connection.

So whose memory must a rehearsal keep? We opened the same instant eight times, each time with the memory of other machines:

| Keep their memory | Promoting the standby |
|---|---|
| shop **and** primary, with or without the standby | **loses the orders** |
| any of the other six sets, a single machine included | solves it |

We [predicted all eight](incidents/failover/PREDICTION.md), and [a free runner](https://github.com/PDGamerSG/turning-point/actions/runs/52970442484) repeats them in a minute. [The incident](incidents/failover/README.md).

## Under the hood

- **One instant of several machines.** All are paused, then captured. TCP connections between them go on in every copy. In 40 copies with 120 busy connections, 4 million messages agreed at both ends: [0 faults](results/failover/one-instant.txt). Without the pause, the same check finds [130](results/failover/careless.txt). [`group.py`](turning_point/engine/group.py)
- **Any mixture of memory and disk** from that instant, machine by machine. The control is exact: the same frozen disk.
- **A patch to Virtax itself.** Virtax sets a copy's clock to the present. So PostgreSQL ends a healthy replication connection in every copy older than 60 seconds. With [our patch](virtax-patch/README.md) a copy can keep the clock of its point, and replication goes on.
- **A point for every new state,** and copies of copies until no new state appears. They held to [72 levels](results/depth.md).
- **It checks itself.** Equal states are merged, and samples are entered another way: 1,260 steps, 0 differences.
- **Networks with no way out:** a command that pays reaches nobody.

All calls are in [`engine/virtax.py`](turning_point/engine/virtax.py), the solver in [`solve.py`](turning_point/solve.py). [In detail](docs/how-it-uses-virtax.md), [design](docs/design.md), [costs](docs/cost.md).

## Try it

- **Nothing to install:** the [website](https://turning-point.pallabdas.me), or clone and open [`docs/view.html`](docs/view.html). Both replay recorded runs.
- **On real Virtax, without a server:** fork, open Actions, allow workflows, run **try** or **group**. Five minutes, no keys. [All ways](docs/running-it.md).
- **Your own runbook:** [a guide](docs/your-own-incident.md). The first check needs only uv and Docker.

[For judges](JUDGES.md).

## What else we found

In software that is not ours, on incidents that we or test users arranged. **The test users were AI agents**, not people:

| | A copy of the disk recommends | On the live machine |
|---|---|---|
| [PostgreSQL, a forgotten delete](incidents/postgres-queue/README.md) | commit the batch | **every order is lost** |
| [Graphile Worker, a locked job](incidents/graphile-worker/README.md) | force-unlock the worker | **the partner gets the order twice** |
| [Mosquitto, a new password](incidents/mosquitto/README.md), by a test user | send the orders again | **every order is booked twice** |
| [Redis, every write refused](incidents/redis/README.md), by a test user | nothing; it looks healthy, and 36 orders are gone | a restart loses them, two other commands save all |
| [etcd, out of space](incidents/etcd/README.md) | compact or disarm | the same: **the disk copy is right** |

One more is [rebuilt from a user's report](incidents/restic/README.md) of a broken restic repository. Its command ruined the running backup on 5 of 5 live machines, and the page says which part of the result we do not trust.

25 published incidents have 414 positions where a command is still needed. In 12 of them the disk copy's advice loses, or part of it does (we first said 16: [correction](docs/evidence.md#correction-of-31-december-2026)). **All 12 had something that existed only in memory.** Where nothing did, and every service ran, the advice was right in 29 of 29. This gives [a rule](docs/when-is-a-disk-copy-enough.md).

The solver checks itself: it repeated 1,260 of its steps on another path, and all ended the same. [All evidence](docs/evidence.md).

**Would a look at the live machine not do?** Mostly, yes. In five of our seven live incidents on one machine a standard command shows the danger, in two it only hints ([our grading](docs/would-a-look-do.md)). So look first. The tool shows what a command causes, and catches the rehearsal that wrongly passes.

**For AI agents.** A small model repaired two of these machines, 40 attempts each way. With its commands first tried in whole copies, no attempt ended in a loss, though 16 stayed unsolved. With disk copies, or none, about half did ([all attempts](docs/agents-with-a-gate.md)). Taught by whole copies, the same model passes 152 of 168 exam problems, taught by disk copies 102 (p < 0.001), [trained again](docs/follow-up.md#3-does-the-result-repeat) 144 against 91. **The gain is on the kinds of problem it had practised**, and a rule that never looks passes 144 too ([all scores](docs/evidence.md#the-exam)).

## Limits

- We or our test users arranged every incident. We cannot say how often real ones are of the losing kind.
- "Nothing helps any more" holds for the listed commands, and for what the incident's own state command shows. If that leaves something out, a verdict can be wrong.
- These are operators' mistakes, not faults of the software. In the first example, prepared transactions are on (off by default).
- **Whole copies misled us too:** a copy has [a new name and another clock](docs/what-a-copy-changes.md). restic decides by both.

[All limits](docs/limits.md), [hard questions](docs/hard-questions.md), [what is new](docs/what-is-new.md), [neighbours](docs/neighbours.md).

## Made for this hackathon

All written for it, from 30 December 2026. Virtax, PostgreSQL, Graphile Worker, Node.js, etcd, Redis, Mosquitto, restic, rest-server, Qwen3-4B and llama.cpp are others' work.

License: [Apache-2.0](LICENSE).
