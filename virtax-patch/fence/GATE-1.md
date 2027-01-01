# Gate 1, as it was tested on a Mac

Virtax documents this case: [One control node](https://docs.virtax.dev/setup/backups.md#one-control-node).
When a control node lost its directory, its manual says to leave the node stopped and
to contact the Virtax team, and not to start it with an empty directory. The node would
forget a vote it cast or changes it accepted. So what the left column shows is no fault
of Virtax. Our change is for the step the manual leaves to the Virtax team: bringing
the node back.

1 January 2027, in Docker, with [`stage.sh`](stage.sh). The predictions are in
[`PREDICTION.md`](PREDICTION.md). Each run is a line in [`runs-mac.tsv`](runs-mac.tsv),
and [`judge.py`](judge.py) counts them. The change is its eighth version,
[`fence.patch`](fence.patch), in a debug build.

| Point | Released 0.1.30, started against the advice of its manual | With the change |
|---|---|---|
| 1. Confirmed changes missing (`lost`) | in 10 of 10 runs | in 0 of 12 |
| 1b. All three agree within 30 s | 0 of 10 | 12 of 12, in 1.5 to 2.2 s |
| 2. A change through V within 10 s | not asked | 12 of 12, in 3.1 to 4.0 s |
| 3. A new cluster takes a change within 30 s (`new`) | 10 of 10 | 10 of 10, in 0.6 to 3.4 s |
| 4. Killed twice, it stays behind the fence (`again`) | not asked | 12 of 12, nothing missing |
| 5. Virtax's `agreeing` tests, unchanged | not run by us | 11 of 11 pass |

With every disk kept, a change was missing in 0 of 10 runs of the released build, and
in 0 of 12 with the change.

The 20 tests of the change itself pass too. One test of Virtax outside `agreeing` fails
with the change, by design. The [limits](README.md#limits) name it.

**Gate 1 passes with this version.**

## Three faults of the fourth version

The fourth version passed the five points and had three faults beside them.

1. **A confirmed change was lost: repaired.** The disk of V is lost. The released build
   starts on the empty folder first and dies early. Then the changed build starts there.
   In `partly` the released build dies with 15, 79 or 143 of about 225 entries. With the
   change nothing was missing in 12 of 12 runs. Where the released build started again
   instead, 11 to 28 confirmed changes were missing in 10 of 10. In a trial run the
   fifth version still lost 20.
2. **A new cluster could stop when its first leader dies: repaired for a leader, a
   limit before that.** In `mixed` the released build ran on all three nodes first, and
   the first leader died at once and for good. The two others took a change in 8 of 8
   runs. In trial runs the fifth version took none in 4 of 4. But the first node that
   takes part can also die before there is a leader. Then the two others wait, in 4 of
   4 runs of `unready`. Nothing was ever confirmed by then. An empty node in its place
   is enough: 4 of 4.
3. **A new cluster could wait for ever when the released build ran on one of its nodes
   first: repaired** by the same rule as the second. One case stays, as a limit: two of
   the three never took an entry of a leader. In `late` that was so, all three waited in
   4 of 4 runs, and the way out worked in 4 of 4.

## More stagings

| Staging | With the change |
|---|---|
| `old`: an old leader wakes up and meets the emptied node | a change missing in 0 of 5. Released build: in 5 of 5 |
| `floor`: the emptied node heard of the newer leader first | in 0 of 5 |
| `upgrade`: node by node, under load | in 0 of 5. Longest gap between two confirmed changes: 0.7 to 0.9 s |
| `once`: all three at once, after a power cut | in 0 of 5 |
| `copy`: an older copy of the folder is put back | **in 4 of 4. The change does not help there** |

## What does not count, and what is not independent

- Two runs had only one change confirmed while O was held still: released `lost` 8 and
  fenced `once` 5. By the rule written down before, they do not count. Later runs
  replace them.
- The runs of the released build in `lost`, `kept`, `new` and `old` are from the time of
  the fourth version. The staging has more parts now, but these four do the same.
- Two runs went on at one time. The two of a pair often had the same rhythm, so they are
  not fully independent.
- In `partly` a small library ends the released build right after it has written its
  log for the 10th, 11th or 12th time.

## The last attack

Somebody who had not seen the change attacked the seventh version, which decides the
same as the eighth. They found no lost change that it causes, and no two leaders that
confirm at one time. They found four orders in which it stops, or comes too late. All
four are in the [limits](README.md#limits).
