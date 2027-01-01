# Bring back a control node that lost its disk

Virtax documents this case: [One control node](https://docs.virtax.dev/setup/backups.md#one-control-node).
When a control node lost its data directory, its manual says to leave that node
stopped and to contact the Virtax team. It says not to start the node with an empty
directory, because the node forgets a vote it cast or changes it accepted.

So nothing on this page is a fault of Virtax. The released build does what its manual
says. This patch is for the step the manual leaves to the Virtax team: bringing the
node back.

It is the third patch in this folder, and stands alone. It is for Virtax 0.1.30. The
two others are for 0.1.28.

## What happens on the released build, against the advice

Three control nodes. One leads, one is a little late, and all three lose power. One
comes back with an empty directory, which the manual forbids. It votes as a new node
would. It can then help the late node to lead, and a change that Virtax had confirmed
is gone.

| A confirmed change is missing, on a Mac | Released 0.1.30, started against the advice of its manual | With the patch |
|---|---|---|
| One disk lost in a power cut | in 13 of 13 runs | in 0 of 10 |
| The same, and the emptied node gets a snapshot, not the log | in 6 of 6 | in 0 of 6 |
| The released build refills the empty directory, and dies with a part | in 13 of 13 | in 0 of 12 |
| An old leader wakes up and meets the emptied node | in 8 of 8 | in 0 of 5 |
| Every disk kept | in 0 of 13 | in 0 of 12 |
| An older copy of the directory is put back | not run | **in 4 of 4** |

The patch was a debug build here. Every counted run is in [`runs-mac.tsv`](runs-mac.tsv),
and [`GATE-1.md`](GATE-1.md) says more about them. [A free runner](https://github.com/PDGamerSG/turning-point/actions/runs/53174461998)
ran both builds on the same stagings with the same outcome.

## What the patch does

A control node that cannot trust its own log takes no changes at first, and gives no
vote that could hurt.

1. It asks the two others how far they are.
2. It takes the highest vote among the answers as its own, so it follows no older
   leader.
3. It follows the leader until it holds the furthest entry among the answers.
4. Then it takes part again.

It keeps what it is doing on its disk, so a restart does not end the wait. A node
cannot trust its log when the log is empty, and when no build with this patch has run
on it before. In a new cluster each node first takes the highest vote among the answers.
Then it says that it has nothing and has forgotten no change. When all three have said
so, they start the cluster.

One exception: a node that led before the upgrade still asks for votes when it starts with
the patch. It can do so at each start until it takes part. It has kept its own vote, and a
node that holds more refuses it.

## How we tested it

- [`PREDICTION.md`](PREDICTION.md): what we expected, committed before the runs, and
  what we got wrong.
- [`stage.sh`](stage.sh): the power cut and fourteen other stagings, in a container.
- [`model/`](model): a walk through every order of events within small limits. It runs
  the patch's own decision code and openraft's own engine, not copies of them.
- [`fence.yml`](../../.github/workflows/fence.yml): both builds on the same stagings,
  the model and Virtax's own tests, on free runners.

Within its limits the model lost no confirmed change with this patch. To see whether it
would notice one, we planted 16 mistakes in the model's copy of the steps around the
decision, one at a time. It finds 14 by itself, and the other two in orders we wrote by
hand. [`GATE-2.md`](GATE-2.md) has the walks, their limits and what they do not show.

## Limits

- **An older copy of the directory is not caught.** The manual forbids that too. The
  copy carries the sign that the node may trust its log, and the patch believes it. A
  confirmed change was missing in 4 of 4 runs.
- **It does not undo what the released build did.** When the released build ran on the
  emptied node and a leader was elected with its vote, a confirmed change can be gone
  already. The patch cannot see that.
- It is for three control nodes. We did not test five.
- It needs the two others. When one disk is lost and another node is down, the cluster
  waits until that node is back. The released build goes on, and may lose a change.
- When two nodes lost their disks, the cluster can stop for good. Do not count on it to
  stop: when the released build refilled one of the two, a change can be lost in
  silence.
- A node that never caught up counts as one that lost its disk. So two such nodes wait
  for ever, also when no disk was lost. The way out is in `stage.sh late`: run the
  released build on the nodes that kept their disks until they hold the same, then
  start all three with the patch.
- Two such nodes wait also when one of them was catching up already, and then the leader
  it follows loses its disk.
- When a new cluster gets the patch in its first moments, and its first leader then dies
  for good, the two others can wait until both are started again. Nothing was confirmed
  by then.
- A call for a vote can come so late that its sender has lost its disk, has caught up and
  leads again. Then that leader confirms nothing until it is started again. We saw this
  in the model only. Such a call would have to outlive the program that sent it.
- A new cluster needs all three nodes for its first leader. The released build needs
  two. So one of Virtax's own tests fails with the patch:
  `a_control_node_that_takes_no_connection_holds_no_proposal_up` starts a new cluster
  with two of three nodes.
- Upgrade all three nodes. At its first start with the patch, each node needs an answer
  from both others, and they have to stay up until it has caught up. In a
  cluster that has begun, an emptied node that alone has the patch waits until the two
  others have it. We waited 4 s between two nodes, and did not test a faster upgrade.
- When the emptied node needs about ten seconds or more to store a snapshot, because its
  disk is slow, it can stop taking changes until it is started again. The released build
  does the same. It happened in 1 of our 6 runs with a snapshot, and no change was lost.
- The loss is a rare coincidence. Our staging brings it about on purpose.
- `kill -9` is not a real power cut. What the system had not yet written to the disk
  is not lost in it.
- The patch keeps the answer of a node that takes part, and uses it later. That is safe only
  because Virtax 0.1.30 has each entry on the leader's own disk before it sends it to the
  others. If a later Virtax wrote its log in the background, one lost disk and one crash of
  the leader could lose a confirmed change. Two comments in the patch, in `fencing.rs`, say
  this wrongly: the one above `stood`, and the one where it keeps the answers.
- The model has small limits, and it knows no snapshots and no time. Our longest staging
  confirmed about 1,800 changes.
- Reviewers found lost changes in the fourth and the eighth version, and a wait without end
  in the ninth. We repaired those. That does not prove that nothing else is left.

## Licence

The patch changes Virtax core code under **PolyForm Noncommercial 1.0.0** with the
Virtax Small Company Exception. See the
[Virtax licence and terms](https://github.com/boxd-sh/virtax/blob/v0.1.30/LICENSE).
The Apache licence of Turning Point does not cover that code.

Required Notice: Copyright (c) 2026 Azin Tech Operating Company B.V.
