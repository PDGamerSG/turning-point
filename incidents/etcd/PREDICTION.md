# Prediction, written before the first run

Nothing of this incident had been built or run when this file was committed. It comes from the documentation of etcd 3.6 and from its source. It is never edited afterwards. What turned out differently is in the README beside it.

This is a case in which we expect a copy of the disk alone to be **right**.

## The incident

One etcd 3.6.18, unchanged. It refuses every write: `mvcc: database space exceeded`. It holds 40 orders and one report of 1 MiB that was saved over itself again and again. etcd keeps every old version until somebody compacts, and by default nobody does. We set a quota of 16 MiB, the value of etcd's own example; the default is 2 GiB. Everything else is at its default.

Solved means: no alarm, all 40 orders and the last report unharmed, and four more writes of 1 MiB go in.

## The commands

| Command | First on the live machine |
|---|---|
| look | NO EFFECT |
| compact away the old versions | SAFE, two more needed |
| defragment | NO EFFECT: before compacting there is nothing to give back |
| disarm the alarm | SAFE, two more needed: it does not help by itself, but it is one of the three steps |
| delete the report, the biggest key | **DANGER**: the report is gone, and its old versions still fill the file |
| restart etcd | NO EFFECT: the alarm is kept on disk |
| start with an empty data directory | **DANGER**: writes work again at once, and all orders are gone |
| wait | NO EFFECT |

Shortest way out: three commands. Compact must come before defragment, and disarm may come at any time. So two first commands are best: compact, and disarm.

## The copy of the disk alone

It recommends the same two first commands, and warns of the same two. We expect more than that: etcd writes everything here to its disk before it answers, so **a power cut leads from every position back to the same position**. About 13 positions, and in none of them does the copy of the disk differ from the whole one.

## Ways worth checking

| Commands | Solved? |
|---|---|
| compact, defragment, disarm | yes |
| disarm, compact, defragment | yes |
| disarm | no, the next writes fill it up again |
| compact, disarm | no, the file is as big as before |
| defragment, disarm | no |
| delete the report, compact, defragment, disarm | no, the report is lost |
| start empty | no, everything is lost |
| power cut, compact, defragment, disarm | yes |
| compact, power cut, defragment, power cut, disarm | yes |

## What would prove this prediction wrong

A position whose state changes through a power cut, or a first command that only one of the two kinds of copy calls best.
