# Turning Point

**Team Vulcan**

- Pallab Das
- Aditya Arnav

Live link: [turning-point.pallabdas.me](https://turning-point.pallabdas.me/)

<p align="center">
  <img src="docs/images/hero.jpg" width="760"
       alt="The website. Its headline says: The rehearsal passed. Then it lost every order. Below it stand two copies of one database. Only the whole copy holds a waiting delete, drawn in yellow.">
</p>

**Which command of your runbook can you never take back?**

It copies running machines, memory included, and tries every command you list from every state they lead to. It says which solve the incident, and after which nothing on your list helps. It runs on [Virtax](https://virtax.dev), which we changed for this. The originals only pause.

## How it works

```mermaid
flowchart LR
  live["Running<br/>machines"]
  subgraph virtax["Virtax, with our patches"]
    point["Point<br/>memory, processes and disk"] --> whole["A whole copy<br/>for each command"]
    point --> disk["A copy of<br/>the disk alone"]
  end
  subgraph solver["Solver · turning_point/solve.py"]
    state["Is this state new?"] --> back["Work backwards<br/>from the solved states"] --> audit["Test the merged<br/>states again"]
  end
  answer["SAFE, DANGER<br/>or UNKNOWN"]

  live --> point
  whole --> state
  disk --> state
  state -- "new: save a point" --> point
  audit -. "something differs" .-> back
  audit --> answer
```

## What we changed in Virtax

**A whole network, copied with its addresses.** Beside running originals, copies normally need new addresses, and every connection between them dies. With [our patch](virtax-patch/README.md#a-copied-network-keeps-its-addresses) each copy keeps its source's addresses, names and open connections, without anything added to the machines. Tried on one worker.

- **How:** Virtax's packet programs already find a machine by scope and address. We added to the cluster's rules a scope that is connected to nothing: about 200 lines without tests.
- **The hard part was names.** Virtax's name server could not listen in a second scope, and questions in a copy's first second could be lost.
- **Proof:** 40 copies of three machines on a free runner, all with the same addresses: 4.7 million messages compared, [0 faults](https://github.com/PDGamerSG/turning-point/actions/runs/53032026219). [3,064 of Virtax's own tests](https://github.com/PDGamerSG/turning-point/actions/runs/53143223883), in the packages we changed, pass.
- **It uncovered a fault in Virtax.** A new network can lose its first question for a name. We captured nine lost ones. [Virtax's makers confirmed the cause](https://github.com/boxd-sh/virtax/issues/3270) by reading the code, and are mending it the way we did.

**A copy that keeps its clock.** A copy's clock jumps by the age of its point. So PostgreSQL ends healthy replication in copies older than 60 seconds. [Our second patch](virtax-patch/README.md#a-copy-keeps-the-clock-of-its-point) prevents it.

Both are for Virtax 0.1.28. The network patch has [no way back](virtax-patch/README.md#what-it-does-not-do): use a throwaway cluster.

**One instant of several machines.** All are paused, for 0.33 s (median), then captured. 4.3 million messages in 40 copies: [0 of 120 connections damaged](results/failover/equal-time/paused.txt). Without the pause: [120 of 120](results/failover/equal-time/running.txt).

## It finds what nobody told it

Two machines can look equal and act differently. We showed our solver a PostgreSQL incident as order counts only. It said that rolling back has **no effect**, and its own audit [agreed](results/learned/queue-dead-old-solver.txt). In truth the rollback destroys the only repair.

The [learner](turning_point/learn.py) finds such hidden states itself. It keeps a point of every state, and tries the same commands from two machines until they act differently. So it needs no description of the machine, only a check that says solved or not, and a signal when work has stopped. [Predicted](incidents/LEARNED-PREDICTION.md), then run on free runners:

| Incident | It sees | States found | Verdicts as with the full description |
|---|---|---|---|
| a delete waits | solved or not | 4 states | [35 of 35](results/learned/queue-live-nothing.json) |
| the delete is gone | solved or not | 3 states | [21 of 21](results/learned/queue-dead-nothing.json) |
| a double booking | booked lines | 6 states | [35 of 35](results/learned/batch-live-state.json) |
| a failover, three machines | two order counts | 4 states | [all 5 at the start](results/learned/failover-counts.json) |

In the failover the hidden difference is one old connection between two machines. The learner is not told. It finds that promoting the standby tells two equal-looking moments apart.

Every step runs twice, from separate copies. If they disagree, there is no answer. What is left is a condition that no test can prove: the machine is deterministic, and has at most one state more than were found. In [20,000 random machines](docs/learn-referee.md), 0 of 17,872 tables inside it held a wrong verdict, and 2,111 of 2,128 outside it did. Learning from snapshots is not new: [how it works, and earlier work](docs/learned-states.md).

**The older solver** needs a full description and audits a sample. When an audit differs, it takes the state out of the proof. It [refused four of a stranger's 26 labs](incidents/others/COURSE.md#where-the-audit-disagreed) and [4 of 15 tables of a MySQL incident](incidents/others/README.md). In our own 14 incidents every command was tried there: 1,260 compared, [0 differed](docs/evidence.md).

## One example

PostgreSQL 17, unmodified, with prepared transactions switched on. Last night's batch still has to be committed. Behind it hangs a `delete from orders`, typed into the wrong window. How do you finish?

| The same instant, tried in | commit the batch | cancel what waits, then commit |
|---|---|---|
| a whole copy: memory, processes and disk | **0 of 436 orders are left**, and no listed command brings them back | **solves it** |
| a copy of the disk alone | **solves it** | **solves it** |
| machines that were never copied | **0 of 436 orders are left**, [5 of 5](https://github.com/PDGamerSG/turning-point/actions/runs/52862958078) | **solves it**, 5 of 5 |

The waiting delete exists only in memory. So a disk copy recommends the command that sets it free. [The run](https://github.com/PDGamerSG/turning-point/actions/runs/52860515954), [the incident](incidents/postgres-queue/README.md).

## When the danger is between two machines

A PostgreSQL primary, a standby, a shop. New connections to the primary fail. The runbook says: promote the standby. Copies of the disks agree. Live, three confirmed orders end up on the wrong server: the shop still holds one old connection.

We opened that instant with all eight mixtures of memory and disk. They go wrong only if the shop **and** the primary keep their memory, [as predicted](incidents/failover/PREDICTION.md) ([run](https://github.com/PDGamerSG/turning-point/actions/runs/52973837348), [incident](incidents/failover/README.md)).

## Quick start

You need [uv](https://docs.astral.sh/uv/). This prints the map of the example above, from recorded results:

```sh
git clone https://github.com/PDGamerSG/turning-point && cd turning-point
uv run python -m turning_point.play --table results/incidents/postgres-queue-live.json
scripts/verify.sh    # every check that needs no Virtax and no Docker
```

- **On real Virtax, without a server:** fork, open Actions, allow workflows, run **try**. Five minutes. [All ways](docs/running-it.md).
- **Your own runbook:** [a guide](docs/your-own-incident.md). The first check needs only uv and Docker.

[For judges](JUDGES.md), [how it uses Virtax](docs/how-it-uses-virtax.md), [design](docs/design.md), [costs](docs/cost.md).

## What else we found

Public software with test data, arranged by us or by test users (**AI agents**):

| | A copy of the disk recommends | On the live machine |
|---|---|---|
| [Celery, three machines, stuck workers](incidents/celery/README.md) | nothing; it has already paid | restart all: **9,000 euros are paid by mistake** |
| [Graphile Worker, a locked job](incidents/graphile-worker/README.md) | force-unlock the worker | **the partner gets the order twice** |
| [Mosquitto, a new password](incidents/mosquitto/README.md), by a test user | send the orders again | **every order is booked twice** |
| [Redis, every write refused](incidents/redis/README.md), by a test user | nothing; 36 orders are gone | a restart loses them, two commands save all |
| [etcd, out of space](incidents/etcd/README.md) | compact or disarm | the same: **the disk copy is right** |

**Strangers wrote** [three incidents](incidents/others/README.md) and the 26 labs, fault and check unchanged. In the labs a server restart solved none and lost 6 of the 22 with a clean answer ([table](incidents/others/COURSE.md)). restic is [rebuilt from a user's report](incidents/restic/README.md).

25 incidents have 414 positions where a command is needed. In 12 of them the disk copy's advice loses, or part of it does. **All 12 had something that existed only in memory.** This gives [a rule](docs/when-is-a-disk-copy-enough.md).

**AI agents:** taught by whole copies, a small model passes 152 of 168 exam problems, by disk copies 102, but a rule that never looks passes 144 ([all results](docs/evidence.md#the-exam)).

## Repository map

| Path | What it holds |
|---|---|
| [`virtax-patch/`](virtax-patch) | our changes to Virtax, with proofs |
| [`turning_point/engine/`](turning_point/engine) | every call to Virtax, and several machines at one instant |
| [`learn.py`](turning_point/learn.py), [`solve.py`](turning_point/solve.py) | the learner, and the older solver |
| [`incidents/`](incidents) | each incident, with its prediction |
| [`results/`](results) | every table the pages quote |
| [`tests/`](tests), [`.github/workflows/`](.github/workflows) | tests, and the public runs |

## Known limits

- We or our test users arranged all incidents but four and the course. We cannot say how often real ones lose. In the course no disk copy advised a loss.
- "Nothing helps any more" holds for the listed commands and for what the state command shows.
- These are operators' mistakes, not faults of the software.
- **A look at the live machine mostly shows the danger** ([our grading](docs/would-a-look-do.md)). Look first.
- **Whole copies misled us too:** a copy has [a new name and another clock](docs/what-a-copy-changes.md).

[All limits](docs/limits.md), [hard questions](docs/hard-questions.md), [what is new](docs/what-is-new.md), [neighbours](docs/neighbours.md).

## Made for this hackathon

Written from 30 December 2026. Virtax and all software named here are others' work, as are RabbitMQ, Node.js, rest-server, Qwen3-4B and llama.cpp.

## License

[Apache-2.0](LICENSE). The patches to Virtax are under [Virtax's own licence](virtax-patch/README.md#licence).
