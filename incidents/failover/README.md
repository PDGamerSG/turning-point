# Fail over to the standby: three machines, and the danger is the connection between two of them

Stock PostgreSQL 17 on two servers, a primary and a standby that follows it, and a shop on a third machine. A firewall rule has been rolled out that refuses every **new** connection to the primary. The shop cannot open one, so it stops selling, and three customers wait. The runbook says: promote the standby.

    docker build -t turning-point-failover incidents/failover
    uv run python -m turning_point.check incidents/failover/incident.toml

| The same instant, tried in | promote the standby | stop the old primary, then promote |
|---|---|---|
| whole copies of all three machines | **three confirmed orders are not on the new server** | **solves it** |
| copies of the three disks | **solves it** | solves it |

The shop still holds one old connection to the primary. A firewall rule for new connections does not end it. When the standby takes writes, the shop sees an open server again and sends the three orders, over the connection it has. The old primary books them, and the customers read "confirmed". Every later order goes the same way until that connection ends. The new server has never heard of any of them.

After a restart from the disks that connection is gone. The shop has to open a new one, and lands on the new server. So the rehearsal passes.

## Whose memory

A connection has two ends. We opened the same instant eight times. Each time another set of the three machines kept its memory, and the others started again from their disks. Then we gave the one command, promote.

| Keep their memory | What promoting does |
|---|---|
| all three | **loses the orders** |
| shop and primary | **loses the orders** |
| shop and standby | solves it |
| primary and standby | solves it |
| only the shop | solves it |
| only the primary | solves it |
| only the standby | solves it |
| none | solves it |

**A whole copy of any single machine would have hidden it.** [`PREDICTION.md`](PREDICTION.md) said so for all eight. A [free GitHub runner](https://github.com/PDGamerSG/turning-point/actions/runs/52966487723) gave the same eight answers in 48 seconds. Every state before and after: [results/failover/whose-memory.json](../../results/failover/whose-memory.json).

## Solved to the end, and what the audit found

[On a free runner](https://github.com/PDGamerSG/turning-point/actions/runs/52970442319) the solver opened 92 copies of the three machines and found 7 positions: 6 can be won, 1 is lost. Promoting first is the only command that loses. The shortest way out has two commands: end the old connection (stop or restart the old primary, or restart the shop), then promote. The audit entered 6 positions by another way and compared 36 commands there: 0 differences. [The table](../../results/failover/table.json).

**Our audit had refused the first run.** It gave "wait" a third time, minutes after the capture, and the standby no longer followed the primary. The reason is the clock. Virtax sets the clock of a copy to the present, so it jumps forward by the age of the point. PostgreSQL ends a replication connection that was silent for 60 seconds, by that clock:

| Copies of one point | Replication |
|---|---|
| opened 3 seconds after it | goes on |
| opened 78 seconds after it | ended: `terminating walsender process due to replication timeout` |

Nothing had been silent. [restic](../restic/README.md) was misled by the same jump. We raised the two timeouts to two hours in this incident, so that the copies stay true to the original. With [our patch to Virtax](../../virtax-patch/README.md) the defaults work too. The log is in [late-copy.txt](../../results/failover/late-copy.txt).

## Can the shop see the danger from order counts alone?

At the start the shop has confirmed no orders in this batch. Stop the old primary and
the counts stay the same. Both copies fail the check. **Promote the standby** is the
shortest test that tells them apart.

| Before promotion | Confirmed before | Found before | Confirmed after | Found after | Check after |
|---|---:|---:|---:|---:|---|
| Start (state 0) | 0 | 0 | 3 | 0 | Fails (state 1) |
| Old primary stopped (state 2) | 0 | 0 | 3 | 3 | Passes (state 3) |

The [thin description](incident-thin.toml) counts receipts and how many of those
orders the shop finds on the server taking new orders. Both database machines report
`{}`. The learner also sees whether a separate copy passes the checkout test.
It found four states. Every other pair differs at once. The old connection explains
the difference in the [memory experiment](#whose-memory). The counts alone cannot
identify its cause.

From the start, promotion is **DANGER**. Stopping the old primary, restarting it or
restarting the shop is **SAFE**. Each leads to state 2, one promotion from success.
Waiting has **NO EFFECT**. A power cut also reaches state 2, but cannot be part of
a repair. The shortest repair reported was to stop the old primary, then promote.

We [compared](../../scripts/compare_failover.py) all five starting verdicts and
that shortest repair, including its length. All agreed with the [full recording](../../results/failover/table.json).
That recording stops at the loss. The learner tried all five commands and the cut
there. Each returned to the loss. Those later steps have no recorded answer to
compare against. The [old check on counts](../../results/learned/failover-old-solver.txt)
refused all five verdicts after three audit disagreements.

| Run on 1 January 2027 | Sequences | Groups of three | Machines | Learner time | Table and certificate |
|---|---:|---:|---:|---:|---|
| [First](https://github.com/PDGamerSG/turning-point/actions/runs/53160626057) | 277 | 1,211 | 3,633 | 44 min 25 s | [First result](../../results/learned/failover-counts.json) |
| [Repeat with the revised learner](https://github.com/PDGamerSG/turning-point/actions/runs/53167973867) | 196 | 851 | 2,553 | 38 min 51 s | [Repeat result](../../results/learned/failover-counts-repeat.json) |

The [prediction](../LEARNED-PREDICTION.md#three-machines-with-only-the-order-counts)
got the four states, witness, verdicts, repair and certificate right. We estimated
3,600 machines and 107 minutes for the first run. It took 33 more machines and
about 63 fewer minutes. The repeat used a smaller set of tests and found the same
transitions and witnesses. Both runs used two repeats, six machine places and
384 MiB per machine. Neither reported a failed test or conflicting observations.

The tables cover every sequence **if** copies behave like the original, the listed
commands and power cut are deterministic, and there are at most five distinguishable
states (four found plus one assumed). Testing cannot prove these assumptions.

## How three machines become one room

[`engine/group.py`](../../turning_point/engine/group.py). The solver is the same as for one machine.

1. **One instant.** All machines are paused, and only then is any of them captured. So whatever one has received, the other has sent. We tested it with three machines that send each other hundreds of numbered messages a second, each with a random token ([`prove_group.py`](../../scripts/prove_group.py)):

    | [On a free runner](https://github.com/PDGamerSG/turning-point/actions/runs/52973837348) | Copies | Connections | Messages compared | Faults |
    |---|---|---|---|---|
    | paused first | 40 | 120 | 4,048,859 | **0** |
    | control: captured one by one while they run | 40 | 120 | 5,618,925 | 147 |

    In the control, 80 times a receiver held messages that its sender, in the same copy, had never sent, and 67 times a connection stood still. The originals stood still for 0.13 seconds (median, at most 0.93), and a copy of the group was ready after 0.7 seconds. No copy reached the outside, or the machines it was copied from, while those reached each other.

    That comparison was not quite fair: the paused copies had up to 30 seconds to recover, the control about one. So we ran both again on 1 January 2027, with 30 seconds each, and counted the connections:

    | [Equal time](https://github.com/PDGamerSG/turning-point/actions/runs/53119286649) | Copies | Messages compared | Wrong data | Stood still | Connections damaged |
    |---|---|---|---|---|---|
    | [paused first](../../results/failover/equal-time/paused.txt) | 40 | 4,284,053 | 0 | 0 | **0 of 120** |
    | [control](../../results/failover/equal-time/running.txt) | 40 | 6,416,282 | 80 | 59 | **120 of 120** |

    Some connections of the control had both faults. This time the originals stood still for 0.33 seconds (median, at most 2.26).
2. **Open connections survive the copy.** Virtax gives a copy a new address, and a TCP connection dies with its address. So the machines talk over a VXLAN network inside the guests, whose addresses never change. The device and its connections are part of the memory. In a copy only the way to the others is set anew.
3. **Every copy of the group is alone.** It gets a Virtax network of its own with no way out. No copy can reach the original or another copy.
4. **Each machine can keep or lose its memory.** One instant can be opened with any mixture.

Other entries of this hackathon copy groups of machines too: [splitbrain](https://github.com/satanrayshe/splitbrain), which also uses VXLAN in the guests, [blackout](https://github.com/swiftbotlabs/blackout), [Ramify](https://github.com/JahanzaibMohsin9/ramify), [vx-ramify](https://github.com/wellavelino/vx-ramify) and more. They look for faults of the cluster, or for a repair. What we add is the runbook solved to the end over such copies, and the test of whose memory decides.

## What is stock and what is ours

**Stock:** PostgreSQL 17 from its official image, streaming replication, `pg_ctl promote`, and `target_session_attrs=read-write`, the option of PostgreSQL's own client that finds the server that takes writes. nftables for the firewall.

**Ours:** the shop ([`shop.py`](shop.py)), about 150 lines. It keeps a connection for its orders, as connection pools do, and tests with a new connection whether it can open, as circuit breakers do. The scripts that start, break and check the machines.

## Honest limits

- We arranged this. That an old connection goes on writing to the old primary after a failover is a known danger, and tools such as [Patroni](https://patroni.readthedocs.io/en/latest/watchdog.html) take care to stop the old primary first. The runbook here does not say so.
- The shop is careful in a way that makes this worse. It holds a connection that works, and does not sell because a new one fails. A shop without that test would have booked the three orders on the old primary before anybody promoted anything. After a failover it too would go on writing there.
- The obvious repair, taking the firewall rule back, is not on the list. In our story it belongs to another team. It would solve the incident.
- The orders are not destroyed. They are on the old primary, and a person could copy them. No listed command does.
- An order that comes with a repeat check would not be booked twice, but it is on the wrong server all the same.
- The standby is asynchronous, as by default.
