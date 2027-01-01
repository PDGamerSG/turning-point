# Gate 1, as it was tested on a Mac

Virtax documents this case: [One control node](https://docs.virtax.dev/setup/backups.md#one-control-node).
When a control node lost its directory, its manual says to leave the node stopped and
to contact the Virtax team, and not to start it with an empty directory. The node would
forget a vote it cast or changes it accepted. So what the left column shows is no fault
of Virtax. Our change is for the step the manual leaves to the Virtax team: bringing
the node back.

1 January 2027, in Docker, with [`stage.sh`](stage.sh). The predictions are in
[`PREDICTION.md`](PREDICTION.md). Each run is a line in [`runs-mac.tsv`](runs-mac.tsv),
and [`judge.py`](judge.py) counts them. The change is its tenth version,
[`fence.patch`](fence.patch), in a debug build.

| Point | Released 0.1.30, started against the advice of its manual | With the change |
|---|---|---|
| 1. Confirmed changes missing (`lost`) | in 13 of 13 runs | in 0 of 10 |
| 1b. All three agree within 30 s | 0 of 13 | 10 of 10, in 1.5 to 4.7 s |
| 2. A change through V within 10 s | not asked | 10 of 10, in 3.1 to 4.4 s |
| 3. A new cluster takes a change within 30 s (`new`) | 10 of 10 | 10 of 10, in 0.6 to 1.7 s |
| 4. Killed twice, it stays behind the fence (`again`) | not asked | 12 of 12, nothing missing |
| 5. Virtax's `agreeing` tests, unchanged | not run by us | 11 of 11 pass |

With every disk kept, a change was missing in 0 of 13 runs of the released build, and
in 0 of 12 with the change.

The 21 tests of the change itself pass too. One test of Virtax outside `agreeing` fails
with the change, by design. The [limits](README.md#limits) name it.

**Gate 1 passes with this version.**

## It had passed before, and that was wrong

The eighth version passed the same five points. Then a reviewer who had not written it
found two orders of events in which it **loses a confirmed change**, with one lost disk.
In both, a node gives its vote, loses its disk before the vote arrives, and starts again
while no node holds an entry of a leader yet. It then said that it had forgotten nothing,
and voted a second time. They ran both orders in our model, not with real programs. The
node has to come back while that vote is still on its way. Virtax waits one second for a
vote, so this is rare.

The ninth version takes the highest vote among the answers as its own before it says that
it is ready. Both orders are now tests in the [model](model/fence_model.rs). They lose a
change when we plant the old rule, and none with the new one.

Somebody else then attacked the ninth version and found no lost change, but a wait
without end, in 3 of 3 runs with the real programs. In the middle of an upgrade the old
leader leads again, and has to take a higher vote. openraft refused that for as long as
the others answered the leader. The tenth version gives the leader's place up first.
`lease` below is that order.

The reviewer of the eighth version also found that our judge could leave out a failed run as one that does not
count. It now fails on each run of the change that lost something or broke off. The
numbers of the earlier versions did not change by this.

## Three faults of the fourth version

1. **A confirmed change was lost: repaired.** The disk of V is lost. The released build
   starts on the empty folder first and dies early. Then the changed build starts there.
   In `partly` the released build dies with a part of the log. With the change nothing
   was missing in 12 of 12 runs. Where the released build started again instead, 11 to
   32 confirmed changes were missing in 13 of 13. In a trial run the fifth version still
   lost 20.
2. **A new cluster could stop when its first leader dies: repaired for a leader, a
   limit before that.** In `mixed` the released build ran on all three nodes first, and
   the first leader died at once and for good. The two others took a change in 8 of 8
   runs. In trial runs the fifth version took none in 4 of 4. But the first node that
   takes part can also die before there is a leader. Then the two others wait, as in 3 of
   4 runs of `unready`. In the fourth they had taken part just before. Nothing was ever confirmed by then. An empty node in its place
   is enough: 4 of 4.
3. **A new cluster could wait for ever when the released build ran on one of its nodes
   first: repaired** by the same rule as the second. One case stays, as a limit: two of
   the three never took an entry of a leader. In `late` that was so, all three waited in
   4 of 4 runs, and the way out worked in 4 of 4.

## More stagings

| Staging | With the change | Released build |
|---|---|---|
| `old`: an old leader wakes up and meets the emptied node | a change missing in 0 of 5 | in 8 of 8 |
| `floor`: the emptied node heard of the newer leader first | in 0 of 5 | not run |
| `snap`: the two others had compacted their logs, so the emptied node gets a snapshot | in 0 of 6. **In one the three never agreed**, see below | in 6 of 6 |
| `lease`: a power cut in the middle of an upgrade, and the old leader has to take a higher vote | in 0 of 8. All three agree after 1.2 to 2.3 s. Ninth version: never, in 3 of 3 | not run |
| `upgrade`: node by node, under load | in 0 of 5. Longest gap between two confirmed changes: 0.7 to 2.0 s | a restart without an upgrade: in 0 of 3, 0.2 s |
| `once`: all three at once, after a power cut | in 0 of 6 | not run |
| `copy`: an older copy of the folder is put back | **in 4 of 4. The change does not help there** | not run |

**The run of `snap` that failed.** We predicted that all three agree in each run. In run 6
the emptied node stopped taking changes while it stored the snapshot. A leader sends a
snapshot again when it has no answer after ten seconds. The Mac was so busy that storing it
took about that long. Then the second copy replaces the first one while the node still reads
it, and the node stops its part in the cluster. So we made only the disk of that node slow,
by 8 to 10 ms for each write it waits for, and emptied it again and again, in trial runs.
The released build stopped in 4 of 9 tries, and the changed one in 3 of 10, with the same
message. With 3 or 6 ms neither build stopped, in 20 and 17 tries, and with 13 ms neither in 2
tries each. So this is not from the change, and the change does not repair it. After a restart
with a quick disk the node held everything again within 1.5 s, in 5 of 5. No change was lost.

In `upgrade` we wait 4 s before the next node. An installer that goes on as soon as the
port answers is faster, and we did not test that.

## The same on a free runner

[This run](https://github.com/PDGamerSG/turning-point/actions/runs/53174461998) built both programs
from commit `924e90a`, the tenth version, and ran both on the same stagings, on x86. Every
run counted.

| Staging | With the change: a change missing | Released build |
|---|---|---|
| `lost` | in 0 of 14. All agree after 1.3 to 3.5 s, votes after 3.1 to 3.7 s | in 14 of 14 |
| `again` | in 0 of 14 | not run |
| `partly` | in 0 of 14 | in 14 of 14 |
| `snap` | in 0 of 8. All three agreed in each run | in 8 of 8 |
| `old` | in 0 of 5 | in 5 of 5 |
| `floor` | in 0 of 5 | not run |
| `lease` | in 0 of 8 | not run |
| `upgrade` | in 0 of 5 | not run |
| `once` | in 0 of 5 | not run |
| `kept` | in 0 of 14 | in 0 of 14 |
| `copy` | **in 3 of 3** | not run |
| `new`: takes a change | 10 of 10 | 10 of 10 |

`mixed` took a change in 8 of 8 runs, and the way out in `late` worked in 4 of 4. In `unready`
the two others waited in 2 of 4 runs, on the Mac in 3 of 4. An empty node in the third place
helped in 4 of 4. Virtax's own tests passed there too, except for the one that fails by design.

## What does not count, and what is not independent

- Three runs had only one change confirmed while O was held still: released `lost` 8 and
  fenced `lost` 1 and 2. By the rule written down before, they do not count. Nothing was
  missing in the two with the change.
- In `lease` 2 and 3 the emptied node had not raised its vote far enough to test anything.
  They ended well and do not count. We ran four more, so that eight do.
- Most runs of the released build are from the time of the fourth version. Runs 21 and
  later are from today's staging, and did the same.
- Up to three runs went on at one time. They often had the same rhythm, so they are not
  fully independent. The Mac was busy with other work during some of them.
- In `partly` a small library ends the released build right after it has written its
  log for the 10th, 11th or 12th time.
- The trial runs this page mentions are not in the table of runs.

## The attacks

Somebody who had not seen the change attacked the seventh version. They found no lost
change that it causes, and four orders in which it stops, or comes too late. All four are
in the [limits](README.md#limits). The review of the eighth version then found the two
lost changes above. So an attack that finds no loss is no proof.

Somebody else attacked the tenth version, which changed one call. They found no lost change
and no wait without end. Their runs were `lease` with constant writes, and most of them with
slow disks. In 19 runs that count, with up to 1,656 confirmed changes each, none was
missing. In 3 of the 19 they killed the old leader just as it gave its place up, and it came
back. They ran the ninth version once in the same way, and it never agreed. These runs are
not in the table of runs.

They found one short wait. A leader that is writing can refuse the higher vote, because its
log has grown since it asked itself how far it is. It asks again after a quarter of a
second. They saw this once, and the next try went through. They never saw two in a row, but
nothing rules that out.
