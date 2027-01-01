# A control node that lost its disk

> Note of 1 January 2027, 19:02 IST, added after gate 1. No prediction below is changed.
> Virtax documents this case: [One control node](https://docs.virtax.dev/setup/backups.md#one-control-node).
> Its manual says to leave such a node stopped and to contact the Virtax team. It says
> not to start it with an empty directory, because the node then forgets a vote it cast
> or changes it accepted. So the loss below is no fault of Virtax: the released build
> does what its manual says. We start it against that advice, to test the one step the
> manual leaves to the Virtax team: bringing the node back.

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

## Added after the first attack

Written on 1 January 2027, before any run of the second version. The first
version passed trial runs of points 1, 3 and 4, nine each, and point 5. Then
somebody who did not write it attacked it. They found no lost change. They found
three ways in which it waited for ever where it did not have to, and that our
staging never tested one part of it. So the change is now a second version, and
only runs of that one count.

What is different in the change:

- A new node says that it is ready before any node takes part. So a node that is
  only late is not taken for one that lost its disk.
- A node behind its fence votes for a candidate that holds all it may have
  forgotten.

We were wrong to say that only the founding gets worse. If the disk of one node
is lost and a second node is down, the cluster waits until the second one is
back. The released build goes on, and may lose a change.

One more staging, which is not one of the five points. The leader is held still,
and the two others elect a newer one. Then the newer one is held still, the
third node loses its disk, and the old leader wakes up.

| Extra | Released 0.1.30 | With the change |
|---|---|---|
| The old leader confirms a change with the help of the emptied node | 5 of 5 | 0 of 5 |
| A confirmed change is missing on a node 30 s later | 5 of 5 | 0 of 5 |

## Added after the second attack

Written on 1 January 2027, before any counted run of the third version.

The second version passed all five points in ten runs each, and the extra
staging in five. We do not count those runs. A model and a second attack then
found faults in it:

- After a step back to the released build and forward again, an old mark could
  make a full node look new. Confirmed changes were lost in 2 of 7 tries.
- While a new cluster starts, a node that was ready waited for all others, even
  when one had begun. One node that died then held up two healthy ones.
- In a rare order of events while a new cluster starts, no node could ever be
  elected again. Nothing confirmed was lost.

We repaired all three. So the change is now a third version, and only runs of
that one count. An empty node now also writes the first entry of its log itself,
with who the control nodes are, before it does anything else.

The second attack also found our staging too kind. It is stricter now:

- `lost` says how many changes were confirmed while O was held still. A run with
  none there is no pass.
- In `again` all three starts of V have to be behind the fence. The old check for
  that could never fail, and is gone.
- `old` only tests that V waits. A new staging, `floor`, lets V hear of the newer
  leader first. Then V meets the old leader alone.

| Extra | Released 0.1.30 | With the change |
|---|---|---|
| `floor`: V follows, and the old leader confirms a change with its help | not asked | V follows in 5 of 5, a change in 0 of 5 |
| `floor`: a confirmed change is missing on a node 30 s later | not asked | 0 of 5 |

The predictions of the five points and of `old` stay as they are.

## Added after the third attack

Written on 1 January 2027, before any counted run of the fourth version.

The third version passed all five points in ten runs each. We do not count those
runs. A third attack, by somebody who had not seen the change before, found that
it still lost confirmed changes in two ways:

- The node loses only the folder of its log, and is started twice before the
  others answer. Changes were missing in 4 of 5 runs.
- The disk is lost, the released build is put back, dies while it catches up, and
  then the changed build runs again. Changes were missing at 1 of 3 moments.

Both came from one new rule, which let a node that was still asking trust its own
log. That rule is gone for such a node. So the change is now a fourth version,
and only runs of that one count. The price: after a step back to the released
build while a new cluster lacked a node, the changed build can wait for ever. The
released build still runs on those folders.

The staging had three more ways to look like a pass. Now:

- A run of `lost` or `again` needs two changes confirmed while O was held still.
  The first of them may be one that O already had. A run with fewer is named,
  does not count, and is done again.
- A run in which no node names a leader to kill is named as broken. So is a run of
  `old` or `floor` without a newer leader.

| Extra, with the scripts of the attack | With the change |
|---|---|
| Only the log folder is lost, two starts, 4 runs | nothing missing |
| Back to the released build, which dies while it catches up, 6 moments | nothing missing |

The predictions of the five points, of `old` and of `floor` stay as they are.

## Added after gate 1

Written on 1 January 2027, before any run of the fifth version. The fourth
version passed the five points. [`GATE-1.md`](GATE-1.md) names three faults that a
fourth attack found beside them. The fifth version changes two rules:

- A node without a mark is taken for a full one only when its log holds an entry
  that a leader wrote. A vote alone is not enough any more.
- The first entry of a log has the same number on each node that is told of the
  same control nodes. So openraft does not cut it away on two of them.

We expect the five points, `old` and `floor` as before, and with the scripts of the
attack:

| Extra | With the fourth version | With the fifth |
|---|---|---|
| The released build ran on the emptied folder and died before it held an entry of a leader | changes missing | nothing missing |
| The first leader of a new cluster dies for good, 12 runs | 8 of 18 found no new leader | 12 of 12 find one |
| The released build ran on one node of a new cluster first, 4 runs | 4 of 4 hung | 4 of 4 come up |

One case stays open. The released build ran on the emptied folder, and died when it
held some entries of a leader but not all. The node then looks like a full one. We
know of no way to see it. So a node whose disk was replaced has to catch up before
it is upgraded.

One prediction failed in the runs of the fifth version. In `floor` run 2 a change
through the old leader was confirmed after 5.3 s, while only it and V ran. We had
predicted none. Nothing was missing. We think that V had caught up before the newer
leader was held still, and then won a proper election with the old leader's vote.
The staging could not show it. It now says who led: `led_by=emptied` is V, and
`led_by=old` is the old leader. With the change `old` must never come up. This was
written before the runs that show it.

## Added after the fifth attack

Written on 1 January 2027, before any run of the sixth version. The fifth attack
found no lost change. It found three ways in which the fifth version stops:

1. One node never caught up before the upgrade: it holds no entry of a leader. Then
   the disk of another is lost. Both look empty, so both wait for ever (2 of 2 runs).
2. In a new cluster the first node that takes part dies at once and for good. The
   two others are ready and wait for it (6 of 6 runs).
3. The released build ran on the nodes of a new cluster first, so each has a first
   entry of its own. The first leader then dies for good, and the two others find no
   new leader until they are restarted (5 of 8 runs).

The sixth version changes one rule, for the third: a log that holds no entry of a
leader gets the shared first entry at the start, also when it has another one.

The first and the second stay, as limits. In the first, two nodes may have forgotten
something, and only the cluster as a whole could tell. To go on would be to lose
changes in silence when two disks were lost. In the second nothing was ever
confirmed.

We expect the five points, `old` and `floor` as before, and:

| Extra | With the fifth version | With the sixth |
|---|---|---|
| Third case, 8 runs | 5 of 8 hung | 8 of 8 find a leader, without a restart |
| Second case, and the dead node comes back with an empty disk, 4 runs | not run | 4 of 4 take a change |
| First case, the way out: the released build runs on the two that kept their disks until both hold the same, then all three are upgraded, 4 runs | not run | 4 of 4 come up, nothing missing |

Added at 19:05 IST, still before any run of the sixth version. The fifth version left
one case of fault 1 open: the released build ran on the emptied folder and died when it
held a part of the log. We had written that we know of no way to see it. That was
wrong. The sixth version changes a second rule for it:

- A log with entries of a leader and no mark no longer counts as a full one. The node
  asks the two others how far they are, follows until it holds the same, and only then
  takes part. It asks a node on the released build with a vote request that cannot win,
  and the answer says how far that node is.

This has a price. Each node of a running cluster does this once, at its first start
with the changed build. So for that first start the two others have to answer. If one
is down, the node waits for it.

We expect, beside all of the above:

| Extra | With the fifth version | With the sixth |
|---|---|---|
| `partly`: V loses its disk, the released build starts there and is killed while it holds a part of the log, then all start with the change, 10 runs | changes missing in some | nothing missing in 10 of 10, all agree within 30 s |
| `upgrade`: a full cluster on the released build gets the changed one node by node, under load, 5 runs | not run | nothing missing, and no gap between two confirmed changes above 10 s |
| An older copy of the folder is put back | not caught | not caught |

## Added after trial runs of the sixth version

Written on 1 January 2027 at 19:28 IST, before any run of the seventh version. In a trial run
of `partly` the fifth version lost 20 confirmed changes and the sixth lost none. One
prediction failed: the way out of the first case. All three nodes still waited at the
end. The late node had written its mark while it waited, and kept to it after the
released build had filled its log.

The seventh version changes one rule for that: a node that was asking, and holds
entries of a leader at its next start, is treated as one with a log and no mark. It
asks the others and follows until it holds the same. Some messages in the log also say
now what is true for such a node. All predictions above stay, and only runs of the
seventh version count.

## Added after the sixth attack

Written on 1 January 2027 at 20:13 IST, before any counted run of the eighth version. Somebody
who had not seen the change attacked the seventh version. They found no lost change,
and no two leaders that confirm at one time. They found four orders that stop it, or
that it cannot repair. We keep them as limits and name them on the page. Two messages
in its log were not true in every case. The eighth version says them in another way, and
decides nothing in another way. Still, only runs of the eighth version count, and all
are made again.

The attack also found faults of our model. It let a node get answers meant for the
program that had run there before. It could not go back to the released build. And it
did not find one of the mistakes we had planted. It has a second walk now, by chance,
with longer runs, and that finds it.

Three more stagings. In trial runs, `mixed` stopped the fifth version in 4 of 4.

| Extra | With the eighth version |
|---|---|
| `mixed`: the third case above as a staging. The two others take a change without a restart, 8 runs | 8 of 8 |
| `once`: a full cluster loses power, and all three start again with the change, 5 runs | nothing missing, all agree within 30 s |
| `copy`: an older copy of the folder is put back, 3 runs | a change missing in 3 of 3: the change does not help there |

## The free runners

Written on 1 January 2027 at 20:53 IST, before the first run of `fence.yml`. Gate 1 passed on
a Mac with the eighth version. The runners have other processors (x86), and the changed
build there is an optimised one. We expect the same from every staging:

- Released build: a confirmed change is missing in all counted runs of `lost`, `partly`
  and `old`, and in none of `kept`.
- With the change: nothing missing in any staging but `copy`, where a change is missing.
  All three agree within 30 s, and the emptied node takes a change within 10 s.
- The model finds every planted mistake, and no loss without one.
- Of Virtax's own tests of `virtax-cluster` one fails with the change, the one the page
  names. It passes without the change.

A slow runner can confirm too few changes while O is held still. Such runs do not count.

## Added after the review before gate 3

Written on 1 January 2027 at 21:14 IST, before any run of the ninth version. Somebody who had
not written the change reviewed the eighth version. They found two orders of events, with
one lost disk, in which **it loses a confirmed change**. They ran both in our model. Both
need a new cluster, or one whose nodes never got an entry of a leader, and a vote that is
still on its way while the node that gave it loses its disk and starts again. Our walks did
not look at such a start. So gate 1 is open again, and only runs of the ninth version count.

The cause: a node said that it had forgotten nothing when no other node held an entry of a
leader. But it can have forgotten a vote. The ninth version takes the highest vote among the
answers as its own before it says so, as it already did in the other case.

The review also found faults in our checks. Runs in which the change failed could be left
out as runs that do not count. `upgrade` did not see a cluster that stops for good at the
end. We repair both first. And the model did not find one mistake we had planted,
`AsksOnce`, in the walk we gave it.

We expect:

| Check | The ninth version |
|---|---|
| The two orders, in the model | no lost change. With the rule of the eighth version as a planted mistake: a lost change in both |
| All stagings of gate 1 | as predicted for the eighth version |
| `upgrade`, with the silence at the end counted and one more change through each node | nothing missing, no gap above 10 s, all three changes taken |
| `AsksOnce` in a walk of an upgrade with one write | a cluster that stops |

One more staging, written at 21:22 IST before any run of it. In all others the emptied node gets
the log entry by entry. A cluster that has run for long has thrown the old entries away, and
sends a snapshot of its state. In `snap` the two others compact their logs with Virtax's own
`compact` command before the power cut. Then it goes on as in `lost`.

| Extra | Released | The ninth version |
|---|---|---|
| `snap`, 6 runs each | a change missing in 6 of 6 | nothing missing, all agree within 30 s, the emptied node got a snapshot |

## Added after the attack on the ninth version

Written on 1 January 2027 at 22:20 IST, before any run of the tenth version. Somebody who had
not seen the change attacked the ninth version, in the model and with the real programs.
They found no lost change. They found an order in which two of three nodes wait without
end, and ran it: 3 of 3 runs that met it hung.

In the middle of an upgrade the power goes. One node loses its disk, and the released build
runs on its empty folder alone for some seconds. So it asks for votes, again and again, with
a higher vote each time. Then the old leader gets the change, is elected, and has to take
that higher vote. openraft lets no vote end the time of a leader that still has one, so the
node never took it. The tenth version says in that one call that the leader itself gives its
place up. It decides nothing in another way, so `fence.rs` and the model stay as they are.
The model could not find this: it has no time.

Our own new walk, of a new cluster that gets the change in its first moments, found a second
case. Its first leader dies for good before anything was confirmed, and the two others wait
until they are started again. We do not repair that. It goes to the limits.

We expect:

| Check | The ninth version | The tenth |
|---|---|---|
| `lease`: the order above, 6 runs | the three nodes never agree | nothing missing, all agree within 30 s, the emptied node takes a change within 10 s |
| All other stagings, and Virtax's tests | as before | as before |
