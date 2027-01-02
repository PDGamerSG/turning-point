# Turning Point

**Team Vulcan**

- Pallab Das
- Aditya Arnav

Live: [turning-point.pallabdas.me](https://turning-point.pallabdas.me/)

<p align="center">
  <img src="docs/images/hero.jpg" width="760"
       alt="The website shows two copies of one database. Only the whole copy holds a waiting delete, drawn in yellow.">
</p>

**Which command of your runbook can you never take back?**

Give Turning Point running machines, your repair commands and a check for success. It tries the commands in whole copies, memory included, and copies of those copies. It finds the shortest repair, and says which command would leave you with no repair at all. The originals are only paused.

```
DANGER     standby: promote         no sequence of these commands wins any more
SAFE       primary: stop            1 more needed after it
WIN KEPT   shop: restart            2 more needed after it
NO EFFECT  wait
Shortest way out: primary: stop, then standby: promote
```

It runs on [Virtax](https://virtax.dev), to which we added [networks that can be copied with their addresses](#what-we-changed-in-virtax).

## Two live clusters that look the same

That answer, shortened, is for one of two clusters, each a PostgreSQL primary, a standby and a shop. New connections to the primary fail, and both shops show three waiting orders. The runbook says: promote the standby. But one shop still holds an old connection to the primary. There, promoting leaves three confirmed orders behind.

A script draws in secret which cluster is which, and prints a hash of the draw first. The [learner](turning_point/learn.py), in another process, gets the machine IDs and the runbook. Of every copy it uses one thing: solved or not. Solved means the shop works and the promoted server alone takes writes. **No single command tells the two apart.** Four trials ([run](https://github.com/PDGamerSG/turning-point/actions/runs/53245728437)):

| The shop | The learner on "promote" | Promote, then stop the old primary, on fresh machines |
|---|---|---|
| kept its old connection | **DANGER**, 4 of 4 | fails with 0 of 3 orders, 4 of 4 |
| was restarted | **SAFE**, 4 of 4 | works with 3 of 3 orders, 4 of 4 |

- Every verdict was [predicted](incidents/LEARNED-PREDICTION.md#the-same-test-with-exactly-one-writer). One trial: three hours, 11,400 machines.
- **All four draws fell the same way**, a chance of 1 in 8. [Four more are running](https://github.com/PDGamerSG/turning-point/actions/runs/53282795245).
- **The attempt before gave no answer.** Most likely [copies had filled the storage](docs/learned-states.md#the-same-test-with-exactly-one-writer). Not counted.
- An earlier test, whose check passes with two writers, drew both ways and was right in [4 of 4 trials](docs/learned-states.md#two-live-clusters-that-look-the-same).
- The fault and the shop are ours. `pg_stat_activity` shows the connection to somebody who looks.

## What we changed in Virtax

**A whole network, copied with its addresses.** Beside running originals, copies normally need new addresses, and their connections die. With [our patch](virtax-patch/README.md#a-copied-network-keeps-its-addresses) each copy keeps addresses, names and open connections, without anything added to the machines. The test above needs it. Tried on one worker.

- **How:** Virtax's packet programs already find a machine by scope and address. We added a scope that is connected to nothing: about 200 lines without tests.
- **Proof:** 40 copies of three machines, all with the same addresses: 4.65 million comparisons of message tokens, history included, [0 faults](https://github.com/PDGamerSG/turning-point/actions/runs/53032026219). In the packages we changed [3,064 tests pass](https://github.com/PDGamerSG/turning-point/actions/runs/53143223883), all but eleven of them Virtax's own.
- **It uncovered a fault in Virtax.** A new network can lose its first question for a name. [Virtax's makers confirmed the cause](https://github.com/boxd-sh/virtax/issues/3270) by reading the code, and are mending it the way we did.

**A copy that keeps its clock.** Else it jumps by the age of the point, and PostgreSQL ends healthy replication in a copy of a 90 seconds old one. [Our second patch](virtax-patch/README.md#a-copy-keeps-the-clock-of-its-point) prevents it.

**Several machines together.** All are paused, captured and resumed, in 0.33 s (median): [0 of 120 busy connections failed](results/failover/equal-time/paused.txt). Captured one by one while running: [120 of 120](results/failover/equal-time/running.txt).

**A control node that lost its disk.** [Virtax's manual](https://docs.virtax.dev/setup/backups.md#one-control-node) says: leave it stopped. Started empty, it can vote a late node into the lead, and a confirmed change is gone. With [our patch](virtax-patch/fence/README.md) it gives no vote that could hurt until it has caught up.

- **Staged power cut, [free runner](https://github.com/PDGamerSG/turning-point/actions/runs/53174461998):** a confirmed change was missing in 14 of 14 runs of the released build, and in 0 of 14 with the patch.
- **A model** runs the patch's own decision code through every order of events within small limits: 4.7 million states in the largest finished walk, nothing lost.
- **Not caught:** an older copy of the directory.

The first two patches are for Virtax 0.1.28, this one for 0.1.30. The network patch has [no way back](virtax-patch/README.md#what-it-does-not-do): use a throwaway cluster.

## Then on faults we did not make

[A stranger's 26 Linux labs](incidents/others/LEARNED.md), their faults, checks and fixes unchanged. The learner saw only whether the author's own check passes, and answered all 26. In the 22 that we can compare with a full description, the two never disagree about which repairs are left. In two labs we had predicted a refusal, because their check had varied before. It answered, and we do not count those.

Most are small. Restarting the lab's server, a container, solved none and lost 6 of the 22 with a clean answer ([table](incidents/others/COURSE.md)).

## How it works

```mermaid
flowchart LR
  live["Running<br/>machines"]
  subgraph virtax["Virtax, with our patches"]
    point["A point of every state<br/>memory, processes, disk"] --> copies["Fresh copies<br/>for each test"]
  end
  subgraph learner["Learner · turning_point/learn.py"]
    same["Do two states act<br/>alike in every test?"] --> final["Final test for<br/>one hidden state more"]
  end
  answer["SAFE, DANGER<br/>or no answer"]

  live -- "paused, captured" --> point
  copies -- "solved or not" --> same
  same -- "no: keep a point" --> point
  final -. "something differs" .-> same
  final --> answer
```

- **It needs no description of your machine.** Only a check that says solved or not, and a signal when work has stopped.
- **Every sequence is tried at least twice, in separate copies.** If they disagree, there is no answer.
- **Conditions that no test can prove:** copies behave like the original, the machine is deterministic, and it has at most one distinguishable state more than were found. In [20,000 random machines](docs/learn-referee.md), 0 of 17,872 tables inside that bound held a wrong verdict, and 2,111 of 2,128 outside it did.
- **Learning from snapshots is not new:** [earlier work](docs/learned-states.md#earlier-work).

Our [older solver](turning_point/solve.py) needs a full description. Given order counts only, it called a rollback harmless that destroys the only repair, and its own audit [agreed](results/learned/queue-dead-old-solver.txt). The learner [finds the danger](docs/learned-states.md).

## Why not a copy of the disk?

Stock PostgreSQL 17, prepared transactions switched on. Last night's batch must still be committed. Behind it hangs a `delete from orders`, typed into the wrong window.

| The same instant, tried in | commit the batch | cancel what waits, then commit |
|---|---|---|
| a whole copy: memory, processes and disk | **0 of 436 orders are left**, and no listed command brings them back | **solves it** |
| a copy of the disk alone | **solves it** | **solves it** |
| machines that were never copied | **0 of 436 orders are left**, [5 of 5](https://github.com/PDGamerSG/turning-point/actions/runs/52862958078) | **solves it**, 5 of 5 |

The delete waits only in memory. [The run](https://github.com/PDGamerSG/turning-point/actions/runs/52860515954), [the incident](incidents/postgres-queue/README.md).

25 incidents have 414 positions where a command is needed. In 12 of them the disk copy's advice loses, or part of it does (13 in [a later run](docs/limits.md)). **All 12 had something that existed only in memory** ([the rule](docs/when-is-a-disk-copy-enough.md)).

In public software, arranged by us or by test users (**AI agents**), the disk copy advised a loss in [Graphile Worker](incidents/graphile-worker/README.md) (the partner gets the order twice) and [Mosquitto](incidents/mosquitto/README.md) (the next reload books orders twice). In [Redis](incidents/redis/README.md) and, apart from the 25, in [Celery](incidents/celery/README.md) it saw nothing to do, and a restart lost orders or money. In [etcd](incidents/etcd/README.md) it was **right**.

Also: [the failover](incidents/failover/README.md) with all eight mixtures of memory and disk, [three incidents by strangers](incidents/others/README.md), and [restic](incidents/restic/README.md), rebuilt from a user's report.

## Quick start

You need [uv](https://docs.astral.sh/uv/). This prints the map of the delete example, from recorded results:

```sh
git clone https://github.com/PDGamerSG/turning-point && cd turning-point
uv run python -m turning_point.play --table results/incidents/postgres-queue-live.json
scripts/verify.sh    # every check that needs no Virtax and no Docker
```

- **On real Virtax, without a server:** fork, open Actions, allow workflows. **try** runs a small incident in five minutes, **learn-live** the earlier blind test in 2.5 hours. [All ways](docs/running-it.md).
- **Your own runbook:** [a guide](docs/your-own-incident.md). The first check needs only uv and Docker.

[For judges](JUDGES.md), [how it uses Virtax](docs/how-it-uses-virtax.md), [design](docs/design.md), [costs](docs/cost.md).

**Code:** [patches](virtax-patch), [learner](turning_point/learn.py), [older solver](turning_point/solve.py), [every call to Virtax](turning_point/engine), [incidents with their predictions](incidents), [every table](results).

## Known limits

- We or our test users arranged all incidents but four and the course. We cannot say how often real ones lose. In the course no disk copy advised a loss.
- "No repair" holds for the listed commands only.
- **A look at the live machine mostly shows the danger** ([our grading](docs/would-a-look-do.md)). Look first.
- **Whole copies misled us too:** a copy has [a new name and another clock](docs/what-a-copy-changes.md).

[All limits](docs/limits.md), [hard questions](docs/hard-questions.md), [what is new](docs/what-is-new.md), [neighbours](docs/neighbours.md).

## Origin and licence

Written for this hackathon from 30 December 2026. Virtax and all software named here are others' work, as are RabbitMQ, Node.js, rest-server, Qwen3-4B and llama.cpp. [Apache-2.0](LICENSE). The patches to Virtax are under [Virtax's own licence](virtax-patch/README.md#licence).
