# The learner in a stranger's 26 Linux labs

The [labs](https://github.com/RomanVihovsky/devops-troubleshooting-labs/tree/883bfb48d34072e41398eb0deca4dfc92f66b56c/linux-lab),
their faults, checks and fixes are their author's, unchanged. Each lab had the four choices of [our earlier run](COURSE.md):
the author's whole fix, a restart of the services, a restart of the lab's server, and a wait. That server is a Docker container:
the restart is `docker restart`, and the Virtax machine around it keeps running. The [learner](../../docs/learned-states.md)
saw one thing of each copy: whether the author's own check passes. Nobody described a machine to it.

We [predicted](LEARNED-PREDICTION.md) the outcome and named [the run that counts](https://github.com/PDGamerSG/turning-point/actions/runs/53183389412)
before it started.

- It gave an answer in 26 of 26 labs. We had predicted 24.
- 22 of them can be compared with a full table of the older solver, 472 verdicts in all. 437 are the same word.
  35 are another word, because the full description shows a change that no later command turns into a different result. In 33 of them
  everything was lost before and stays lost, in 2 a repair was there before and is there after. The two disagree about which repairs are left in 0.
- In the six labs where the restart of the server takes away the last repair, the learner said so. It reported no loss that the full tables do not have.
- It opened 21,954 copies and learned for 24 hours in all, several labs at a time, setup not counted. Each lab needed fewer copies than we had estimated.

## Where we were wrong

**Labs 02 and 04: an answer where we expected none.** In our earlier runs the author's check of these two sometimes passed
with the fault still there. So we predicted that two repeats would disagree, and that the learner would refuse. They never did.
In all 4,736 sequences of all labs, each tried at least twice, there were 0 disagreements. We do not know why. The learner waits for [a short signal](devops-labs/settled.sh), and the older solver waited until a long description had held still, so the check
ran at another moment. Each copy had 1.5 GiB in place of 2.5, eight ran at a time in place of three, and one of the two labs is about
memory. Or the check still varies, too rarely to be seen. With 187 sequences in one lab, a difference that shows in one of a hundred can
easily stay hidden. **These two answers stand on a condition that we had seen broken before. Do not count them as right.** We have nothing to compare them with.

**Labs 05 and 17** have no full table either. The older solver had refused them because its description varied, single parts of
the check among it. The check as a whole had not varied, so we predicted an answer, and got one.

## What this does not show

- Most of these labs are easy for it. In 19 of them the table has four states: broken or fixed, each with the server running or stopped.
- The labs were known to us. We had their tables from the older solver. So this tests the learner, not our guess about the labs.
- Only the author's fix solves any of them, and we gave it as one command.
- Two [pilots](LEARNED-PREDICTION.md#the-pilot-and-what-changed-after-it) came before. The first gave no answer, and we changed the signal and the memory settings after it.

## Every lab

"Other word" counts the verdicts where only the full description shows a change, and the same repairs are left. A minus: there is no full table to compare with.

| Lab | States | Same word | Other word | Repairs differ | Copies | Minutes | As predicted |
|---|---:|---:|---:|---:|---:|---:|---|
| [01 cpu-hog-respawns](../../results/others/learned/01.json) | 4 | 16 | 0 | 0 | 867 | 79 | yes |
| [02 load-high-cpu-idle](../../results/others/learned/02.json) | 4 | - | - | - | 867 | 59 | **no** |
| [03 zombie-army](../../results/others/learned/03.json) | 4 | 16 | 0 | 0 | 867 | 50 | yes |
| [04 oom-killed-worker](../../results/others/learned/04.json) | 4 | - | - | - | 867 | 76 | **no** |
| [05 too-many-open-files](../../results/others/learned/05.json) | 4 | - | - | - | 883 | 73 | yes |
| [06 who-writes-this-log](../../results/others/learned/06.json) | 4 | 16 | 0 | 0 | 867 | 56 | yes |
| [07 disk-full-nothing-there](../../results/others/learned/07.json) | 3 | 22 | 6 | 0 | 611 | 23 | yes |
| [08 no-space-df-says-free](../../results/others/learned/08.json) | 3 | 15 | 1 | 0 | 579 | 24 | yes |
| [09 root-cannot-edit](../../results/others/learned/09.json) | 4 | 16 | 0 | 0 | 867 | 50 | yes |
| [10 uploads-vanished](../../results/others/learned/10.json) | 3 | 23 | 5 | 0 | 579 | 25 | yes |
| [11 root-permission-denied](../../results/others/learned/11.json) | 4 | 23 | 1 | 0 | 867 | 48 | yes |
| [12 nginx-403](../../results/others/learned/12.json) | 4 | 16 | 0 | 0 | 867 | 50 | yes |
| [13 ssh-key-refused](../../results/others/learned/13.json) | 4 | 16 | 0 | 0 | 867 | 54 | yes |
| [14 chmod-not-executable](../../results/others/learned/14.json) | 4 | 16 | 0 | 0 | 867 | 44 | yes |
| [15 sudo-rule-ignored](../../results/others/learned/15.json) | 4 | 16 | 0 | 0 | 867 | 48 | yes |
| [16 service-wont-start](../../results/others/learned/16.json) | 4 | 16 | 0 | 0 | 879 | 65 | yes |
| [17 stuck-activating](../../results/others/learned/17.json) | 4 | - | - | - | 867 | 71 | yes |
| [18 cron-job-never-ran](../../results/others/learned/18.json) | 4 | 16 | 0 | 0 | 891 | 125 | yes |
| [19 port-already-in-use](../../results/others/learned/19.json) | 4 | 16 | 0 | 0 | 879 | 59 | yes |
| [20 shared-library-missing](../../results/others/learned/20.json) | 4 | 31 | 1 | 0 | 867 | 47 | yes |
| [21 its-always-dns](../../results/others/learned/21.json) | 3 | 38 | 10 | 0 | 579 | 28 | yes |
| [22 works-only-locally](../../results/others/learned/22.json) | 3 | 21 | 3 | 0 | 579 | 24 | yes |
| [23 five-second-delay](../../results/others/learned/23.json) | 3 | 32 | 8 | 0 | 579 | 27 | yes |
| [24 https-expired](../../results/others/learned/24.json) | 6 | 24 | 0 | 0 | 1,899 | 123 | yes |
| [25 boss-borked-nginx](../../results/others/learned/25.json) | 4 | 16 | 0 | 0 | 879 | 58 | yes |
| [26 who-attacked-us](../../results/others/learned/26.json) | 4 | 16 | 0 | 0 | 867 | 50 | yes |

`uv run python scripts/learned_labs.py` prints this table again from [the files](../../results/others/learned).
