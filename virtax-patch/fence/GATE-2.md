# Gate 2, a walk through every order of events

[`model/`](model) runs the patch's own decision code and openraft's own engine, for three
control nodes. Messages come late, in any order or never. Nodes crash, and one loses its
disk. After every step the model asks two questions. Is a confirmed change still there? Can the cluster
still come to rest, so that it takes changes again? It asks the second one for a sample of the
states only.

1 January 2027, with the tenth version of the patch. [This run](https://github.com/PDGamerSG/turning-point/actions/runs/53174461998)
of a free runner, from commit `924e90a`, has all the numbers below.

## The walks

These came to their end, on a free runner and before that on a Mac. The numbers differ a little from run to run, as several threads walk at one time.

| Start | Limits | States | Confirmed change lost |
|---|---|---|---|
| A running cluster | 2 terms, 1 write, 1 crash, 1 lost disk | 4,673,859 | none |
| A new cluster | 1 term, no write, 1 crash, 1 lost disk | 1,772,547 | none |
| A new cluster, each node with a first entry of its own | 1 term, no write, 1 crash, 1 lost disk | 3,929,773 | none |

These are smaller than they sound. A node can lose its disk only while it is stopped, and the
one crash is what stops it. So in these walks no other node ever stops, and the emptied node
is never stopped again while it waits. In the two without a write, all that is ever confirmed
are the cluster's own first entries.

These two we cut short, after 50 and after 20 minutes:

| Start | Limits | States | Confirmed change lost |
|---|---|---|---|
| The released build, and each node gets the patch once | 2 terms, no write, 1 lost disk that may get a part of its log back | 139,575,425 | none |
| A new cluster of the released build, and each node gets the patch once | 1 term, 1 write, 1 lost disk | 56,503,022 | none |

The second asks only whether a change is lost, not whether the cluster comes to rest. We know
that it can stop, see below.

Then long runs by chance, with up to three lost disks, one after the other, four crashes,
three writes and starts of the released build in between: 896,952 runs, 821,868 lost disks,
5,296,166 confirmed entries, none lost.

### What the walks found that stops a cluster

- A new cluster gets the patch in its first moments. Its first leader dies for good before
  anything was confirmed. The two others can have taken their first entry back for the
  leader's, and hold nothing. Then nobody can be elected until both are started again.
- Two nodes that never got an entry of a leader wait for ever, also when no disk was lost. In
  the runs by chance of a new cluster that gets the patch, about one in four ended so.

Both are in the [limits](README.md#limits).

## Planted mistakes

Each one makes the steps around the decision wrong, in the model's own copy of them. The
decision code itself stays as it is in the patch. The model has to find each one.

| Mistake | Found |
|---|---|
| No fence at all | a lost change |
| Hears a leader while it still asks | a lost change |
| Forgets the highest vote it was told | a lost change |
| Votes while it still follows | a lost change |
| Asks only one of the two others | a lost change |
| Follows to the least far answer, not the furthest | a lost change |
| Does not keep on disk what it is doing | a lost change |
| Trusts a log that the released build filled | a lost change |
| Trusts a vote that the released build cast | a lost change |
| Trusts its log while it still asks | a lost change, by chance, in run 874 |
| Writes its mark before the vote it was told | a lost change |
| Keeps a first entry of its own | a cluster that stops |
| Starts a new cluster before all are ready | a cluster that stops |
| Writes no first entry | a cluster that stops |
| Says it is ready without taking the others' highest vote, as our eighth version did | a lost change, in two orders written by hand |
| Asks the others only once | a cluster that stops, in an order written by hand |

**The model did not find the last two by itself.** A reviewer found the first of them, which
was a real fault of our eighth version. The second one was in our list from the start. The
walk we had for it ended without finding it, after 3,848,497 states. With these three orders
in the tests, all 16 are found.

## What it does not show

- The limits are small. Two lost disks, two writes or a third term are only in the runs by
  chance.
- It knows no snapshots, no time and no changes to who is a member. It also leaves out a
  write that is in memory and not yet on the disk. So it could not find that a leader
  refused a higher vote for as long as others answered it. Somebody found that with the real
  programs, and the tenth version repairs it.
- The patch uses the answer of a node that takes part also later. That is safe only because
  Virtax 0.1.30 has each entry on the leader's own disk before it sends it to the others. We
  read that in its source. A reviewer wrote a model of their own with a log that is written in
  the background. There one lost disk and one crash of the leader lost a confirmed change.
- What the patch does around a decision is written again in the model, in the same order:
  write the vote, then the mark, then open. So is the sending of messages.
- It is a model. Its network and its disks are not real ones. The stagings in
  [`GATE-1.md`](GATE-1.md) are for that.
