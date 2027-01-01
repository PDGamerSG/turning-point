# Gate 2, a walk through every order of events

[`model/`](model) runs the patch's own decision code and openraft's own engine, for three
control nodes. Messages come late, in any order or never. Nodes crash, and one loses its disk. After
every step the model asks two questions. Is a confirmed change still there? Can the cluster
still come to rest, so that it takes changes again? It asks the second one for a sample of the
states only.

1 January 2027, on a Mac, with the eighth version of the patch.

## Walks that came to their end

| Start | Limits | States | Confirmed change lost |
|---|---|---|---|
| A running cluster | 2 terms, 1 write, 1 crash, 1 lost disk | 4,672,983 | none |
| A new cluster | 1 term, 1 crash, 1 lost disk | 1,772,547 | none |
| A new cluster, each node with a first entry of its own | 1 term, 1 crash, 1 lost disk | 3,929,102 | none |

In each of them one of 50 states was asked the second question, and all of those came to rest.

## Planted mistakes

Each one is a change to the patch that makes it wrong. The model has to find it.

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

All 14 were found. A fifteenth, asking the others only once, and the walks that take longer
were still running when this was written. So were the long runs by chance.

## What it does not show

- The limits are small. Two lost disks, two writes or a third term are in none of the walks
  above.
- It knows no snapshots, no time and no changes to who is a member. It also leaves out a
  write that is in memory and not yet on the disk.
- What the patch does around a decision is written again in the model, in the same order:
  write the vote, then the mark, then open. So is the sending of messages.
- It is a model. Its network and its disks are not real ones. The stagings in
  [`GATE-1.md`](GATE-1.md) are for that.
