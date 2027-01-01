# Gate 2, a walk through every order of events

[`model/`](model) runs the patch's own decision code and openraft's own engine, for three
control nodes. Messages come late, in any order or never. Nodes crash, and one loses its
disk. After every step the model asks two questions. Is a confirmed change still there? Can the cluster
still come to rest, so that it takes changes again? It asks the second one for a sample of the
states only.

1 January 2027, on a Mac, with the ninth version of the patch.

## The walks

The walks run again with this version, and their numbers come here when they end.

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

- The limits are small. Two lost disks, two writes or a third term are in none of the walks
  above.
- It knows no snapshots, no time and no changes to who is a member. It also leaves out a
  write that is in memory and not yet on the disk.
- What the patch does around a decision is written again in the model, in the same order:
  write the vote, then the mark, then open. So is the sending of messages.
- It is a model. Its network and its disks are not real ones. The stagings in
  [`GATE-1.md`](GATE-1.md) are for that.
