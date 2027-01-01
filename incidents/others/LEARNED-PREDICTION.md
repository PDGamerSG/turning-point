# What the learner will find in a stranger's 26 labs

Written on 1 January 2027, before any run of the learner on these labs. We know the
[tables of the older solver](COURSE.md). So this predicts the learner, not the labs.

The labs, their faults, checks and fixes are [the author's](https://github.com/RomanVihovsky/devops-troubleshooting-labs/tree/883bfb48d34072e41398eb0deca4dfc92f66b56c/linux-lab),
unchanged. The four choices are the same as before. New: the learner sees one thing, whether the
author's own check passes. Our long description of each lab is used only to notice when the
machine has come to rest. None of it is shown to the learner.

We replayed the recorded tables with `extra = 1` and two repeats.

| Labs | States | Copies | We expect |
|---|---:|---:|---|
| 01, 03, 06, 09, 11 to 16, 18, 19, 20, 25, 26 | 4 | about 1,000 | an answer, with the verdicts of the full table |
| 07, 08, 10, 21, 22, 23 | 3 | about 670 | the same, and DANGER for the server restart |
| 24 | 6 | about 2,100 | the same, if it fits into the time of a runner |
| 05, 17 | 4 | about 1,000 | an answer. The older solver gave none, because its description varied. The check did not |
| 02, 04 | none | none | no answer: the author's check itself varied between equal copies |

Where the full description shows a change without any consequence, the learner says NO EFFECT and the
full table WIN KEPT. We count these apart. We expect them in 07, 08, 10, 11, 20, 21, 22 and 23.

So we expect an answer in 24 of 26 labs, no DANGER missed and none invented. A lab may fail for a
plain reason: these machines are big, a runner has 16 GB, and a job may last six hours. Then it counts
as no answer. Each copy gets 1.5 GiB here, and had 2.5 GiB before.

**Pilot.** Labs 07, 09 and 24 run first, to see whether it fits. If settings change after that, this
page will say so.

## The pilot, and what changed after it

[The first pilot](https://github.com/PDGamerSG/turning-point/actions/runs/53171748445) gave no answer. Lab 24
ended after 50 copies with "no worker has room for the machine". Labs 07 and 09 were stopped by us
after an hour. At that pace one lab would have taken ten hours: for every look the long description
was made, with a hash of all changed files, only to see whether the machine had come to rest.

Three things are different now. A [short signal](devops-labs/settled.sh) says when a lab has come to rest: every
server has booted, and cron has had its minute. The long description is not made at all, so nothing of it
can reach the learner. And the worker may promise twice its memory. The predictions above stay as they are.

In the [second pilot](https://github.com/PDGamerSG/turning-point/actions/runs/53179821825) lab 07 gave an answer in 24 minutes with 611 copies:
three states, and every verdict as in the full table. Labs 09, 13 and 24 were still running when all
26 labs were started with the same settings. **That run of all 26 is the one that counts,** for 07 too.

**What came of it:** [LEARNED.md](LEARNED.md). Nothing above was changed after that run. One sentence above was wrong: where the learner says NO EFFECT
and the full table another word, that word is mostly UNKNOWN, because all was lost before. It is WIN KEPT in 2 of 35.
