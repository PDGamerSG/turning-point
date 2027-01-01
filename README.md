# Turning Point

**Which command of your runbook can you never take back? And does the place where you rehearse it hide that from you?**

It tries every command you list in copies of live machines, memory included, from every state they lead to. It tells you which ones solve the incident, and after which ones nothing on your list helps. It works in [Virtax](https://virtax.dev) copies. The original only pauses for a moment.

## One example

Stock PostgreSQL 17. Last night's batch marked 40 of 436 orders as paid and still has to be committed. Behind it hangs a `delete from orders`. Somebody typed it into the wrong window and closed the terminal. The server has not noticed. How do you finish the batch?

| The same instant, tried in | commit the batch | end whoever waits, then commit |
|---|---|---|
| a whole copy: memory, processes and disk | **0 of 436 orders are left**, and no listed command brings them back | **solves it** |
| a copy of the disk alone | **solves it** | **solves it** |
| machines that were never copied | **0 of 436 orders are left**, [5 of 5](https://github.com/PDGamerSG/turning-point/actions/runs/52862958078) | **solves it**, 5 of 5 |

The waiting delete exists only in memory. So a rehearsal on a copy of the disk passes, and recommends the command that sets it free. [The run](https://github.com/PDGamerSG/turning-point/actions/runs/52860515954), [the incident](incidents/postgres-queue/README.md).

## Under the hood

- **One instant of several machines.** All are paused, then captured. Their TCP connections go on in each copy. 4.3 million messages compared in 40 copies: [0 of 120 connections damaged](results/failover/equal-time/paused.txt). Without the pause: [120 of 120](results/failover/equal-time/running.txt). [`group.py`](turning_point/engine/group.py)
- **Virtax changed so that a whole network can be copied.** Copies normally need new addresses, and their connections die. With [our patch](virtax-patch/README.md#a-copied-network-keeps-its-addresses) every copy has the addresses of its source. So the check works on running machines of any image with `sh` and `timeout` ([proof](scripts/prove_check_group.py)). It uncovered [a fault in Virtax itself](virtax-patch/README.md#how-a-copied-network-works), now cured.
- **Virtax changed so that a copy can keep its clock.** Otherwise PostgreSQL ends healthy replication in copies older than 60 seconds ([patch](virtax-patch/README.md#a-copy-keeps-the-clock-of-its-point)).
- **A point for every new state,** and copies of copies until no new state appears. Tested to [72 levels](results/depth.md).
- **It checks its own merging.** States it took for equal were entered another way, and every command tried there: 1,260 compared, [0 differed](docs/evidence.md).
- **Networks with no way out:** payments reach nobody.

Code: [`virtax.py`](turning_point/engine/virtax.py), [`solve.py`](turning_point/solve.py). [In detail](docs/how-it-uses-virtax.md), [design](docs/design.md), [costs](docs/cost.md).

## When the danger is between two machines

Stock PostgreSQL on a primary and a standby, and a shop on a third machine. A firewall refuses new connections to the primary, and the runbook says: promote the standby. Copies of the three disks agree. Live, three confirmed orders end up on the wrong server: the shop still holds one old connection.

Whose memory must a rehearsal keep? We opened one instant eight times:

| Keep their memory | Promoting the standby |
|---|---|
| shop **and** primary, with or without the standby | **loses the orders** |
| the other six sets | solves it |

We [predicted all eight](incidents/failover/PREDICTION.md). [A free runner](https://github.com/PDGamerSG/turning-point/actions/runs/52973837348) agrees. [The incident](incidents/failover/README.md).

## Try it

- **Nothing to install:** the [website](https://turning-point.pallabdas.me), or [`docs/view.html`](docs/view.html) in a clone.
- **On real Virtax, without a server:** fork, open Actions, allow workflows, run **try** or **group**. Five minutes, no keys. [All ways](docs/running-it.md).
- **Your own runbook:** [a guide](docs/your-own-incident.md). The first check needs only uv and Docker.

[For judges](JUDGES.md).

## What else we found

In software that is not ours, arranged by us or by test users, who were **AI agents**, not people:

| | A copy of the disk recommends | On the live machine |
|---|---|---|
| [PostgreSQL, a forgotten delete](incidents/postgres-queue/README.md) | commit the batch | **every order is lost** |
| [Celery, three machines, stuck workers](incidents/celery/README.md) | nothing; it has already paid | restart all: **9,000 euros are paid by mistake** |
| [Graphile Worker, a locked job](incidents/graphile-worker/README.md) | force-unlock the worker | **the partner gets the order twice** |
| [Mosquitto, a new password](incidents/mosquitto/README.md), by a test user | send the orders again | **every order is booked twice** |
| [Redis, every write refused](incidents/redis/README.md), by a test user | nothing; it looks healthy, and 36 orders are gone | a restart loses them, two other commands save all |
| [etcd, out of space](incidents/etcd/README.md) | compact or disarm | the same: **the disk copy is right** |

**Three incidents were written by strangers**, [fault and check unchanged](incidents/others/README.md). In one author's whole course of 26 labs, a server restart solved none and lost 6 of the 22 with a clean answer ([table](incidents/others/COURSE.md)). restic is [rebuilt from a user's report](incidents/restic/README.md).

25 of our incidents have 414 positions where a command is needed. In 12 of them the disk copy's advice loses, or part of it does (we first said 16: [correction](docs/evidence.md#correction-of-31-december-2026)). **All 12 had something that existed only in memory.** Where nothing did, and every service ran, the advice was right in 29 of 29. This gives [a rule](docs/when-is-a-disk-copy-enough.md).

**Would a look at the live machine not do?** Mostly. In five of our seven one-machine incidents a standard command shows the danger, in two it hints ([our grading](docs/would-a-look-do.md)). So look first.

**For AI agents.** A small model repaired two of these machines, 40 attempts each way. With its commands first tried in whole copies, no attempt ended in a loss, though 16 stayed unsolved. With disk copies, or none, 17 to 28 of 40 did ([all attempts](docs/agents-with-a-gate.md)). Taught by whole copies, the same model passes 152 of 168 exam problems, taught by disk copies 102 (p < 0.001), [trained again](docs/follow-up.md#3-does-the-result-repeat) 144 against 91. **The gain is on the kinds of problem it had practised**, and a rule that never looks passes 144 too ([all scores](docs/evidence.md#the-exam)).

## Limits

- We or our test users arranged all incidents but four and the course. We cannot say how often real ones lose.
- "Nothing helps any more" holds for the listed commands, and for what the incident's own state command shows. If that leaves something out, a verdict can be wrong.
- These are operators' mistakes, not faults of the software. The first example needs prepared transactions, off by default.
- **Whole copies misled us too:** a copy has [a new name and another clock](docs/what-a-copy-changes.md). restic decides by both.

[All limits](docs/limits.md), [hard questions](docs/hard-questions.md), [what is new](docs/what-is-new.md), [neighbours](docs/neighbours.md).

## Made for this hackathon

Written from 30 December 2026. Virtax and all software named above are others' work, as are RabbitMQ, Node.js, rest-server, Qwen3-4B and llama.cpp.

License: [Apache-2.0](LICENSE).
