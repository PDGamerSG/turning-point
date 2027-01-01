# A control node that lost its disk

Written on 1 January 2027, before any run of the changed build. Nothing of the
change was compiled yet when this page was committed.

## What we had already seen

On the released Virtax 0.1.30, on this staging, a change that Virtax had
confirmed was gone in 4 of 4 runs. With the same kill and the disk kept it was
gone in 0 of 4. Those eight runs came before this page. They are not counted
below.

An earlier staging of ours was unfair. It stopped the only node that held the
change. We do not use it here.

## The staging

Three `virtax-control` programs in one container, each with its own address and
its own folder. One of them leads. Call it L. The next one is V, the third is O.

1. A loop makes networks through L. It notes each one Virtax confirmed.
2. After two seconds O is held still for 0.4 seconds, as a busy host can be.
3. All three are killed at once, as in a power cut.
4. The folder of V is removed. L and O keep theirs.
5. V and O start. Eight seconds later L starts.
6. We ask each node for its networks and compare them with the notes.

A run counts as lost when a confirmed network is missing on any node at the end.
A run in which Virtax confirmed nothing, or in which we could not ask a node, is
named and not counted as a pass.

## The change

A control node that starts with an empty folder writes a mark first. While it
has the mark it does not vote and does not ask for votes. It asks both other
nodes how far they are. It follows the leader as usual. It votes again when both
have answered and it holds all that they held. If both others are empty as well,
there is nothing to lose, and the three start a new cluster.

## Five points

| Point | Released 0.1.30 | With the change |
|---|---|---|
| 1. The staging, 10 runs. Confirmed networks lost | in 10 runs, and at least 9 | in 0 runs |
| 1b. All three hold the same networks within 30 s of L's start | not in the lost runs | 10 of 10, in about 8 s |
| 2. Afterwards L is killed. A change through V is confirmed within 10 s | not asked | 10 of 10, in about 4 s |
| 3. A new cluster, each node started when the one before answers on its port. A change is confirmed within 30 s of the last start | 10 of 10 | 10 of 10, in about 4 s |
| 4. V is killed and started again while it waits, and once more just after L is back. It still does not vote, and nothing is lost | not asked | 10 of 10 |
| 5. Virtax's own `agreeing` tests, unchanged | pass | pass |

We expect one thing to get worse. A new cluster needs all three nodes for its
first leader. The released build needs two.

If a point fails, it stays in the results as failed. The test is not changed to
make it pass.
