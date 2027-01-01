# Gate 1, as it was tested on a Mac

Virtax documents this case: [One control node](https://docs.virtax.dev/setup/backups.md#one-control-node).
When a control node lost its directory, its manual says to leave the node stopped and
to contact the Virtax team, and not to start it with an empty directory. The node would
forget a vote it cast or changes it accepted. So what the left column shows is no fault
of Virtax. Our change is for the step the manual leaves to the Virtax team: bringing
the node back.

**This page is about the fourth version, and is out of date.** It passed the five
points, and the three faults below were open. Gate 1 counts only for a version in which
they are repaired or stated as limits.

1 January 2027, in Docker, with [`stage.sh`](stage.sh). The predictions are in
[`PREDICTION.md`](PREDICTION.md). Each run is a line in [`runs-mac.tsv`](runs-mac.tsv).
The change is its fourth version, [`fence.patch`](fence.patch), in a debug build.

| Point | Released 0.1.30, started against the advice of its manual | With the change |
|---|---|---|
| 1. Confirmed changes missing | in 10 of 10 runs | in 0 of 10 |
| 1b. All three agree within 30 s | 0 of 10 | 10 of 10, in 1.5 to 4.4 s |
| 2. A change through V within 10 s | not asked | 10 of 10, in 3.0 to 6.8 s |
| 3. A new cluster takes a change within 30 s | 10 of 10 | 10 of 10, in 0.6 to 2.9 s |
| 4. Killed twice, it stays behind the fence | not asked | 10 of 10, nothing missing |
| 5. Virtax's `agreeing` tests, unchanged | not run by us | 11 of 11 |

With every disk kept, the released build lost nothing in 10 runs.

Two runs do not count, by the rule written down before: released `lost` 8 and
fenced `again` 6. Each had only one change confirmed while O was held still. Runs
with the number 11 replace them.

`old`: a confirmed change was missing in 5 of 5 runs of the released build, and in
0 of 5 with the change. `floor`: nothing missing in 5 of 5 with the change.

## What is still wrong with this version

Somebody who did not write the change attacked it again. The five points did not
break. These did:

1. **A confirmed change is lost.** The disk of V is lost. The released build starts
   on the empty folder first and dies early. Then the changed build starts there.
   It sees a vote and no mark, and takes V for a full node. 30 of 90 confirmed
   changes were missing in 5 of 5 runs in which V took part.
2. **A new cluster can stop.** Its first leader dies for good right after its
   election. The two others found no new leader in 8 of 18 runs, until they were
   restarted. The released build did in 12 of 12.
3. **A new cluster can wait for ever** when the released build ran on one of its
   nodes first. 4 of 4 runs.

We mean to repair these next. Then all five points are run again.
