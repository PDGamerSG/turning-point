# Hard questions

What an engineer who knows Virtax might ask, with short answers and where to check them. Where we do not know, it says so.

**1. Is this not just replaying commands from one snapshot?**
No path is ever replayed. When a command leads to a state we have not seen, that machine gets a point of its own, and the next commands start from copies of that point. The first machine is armed once and closed. Calls: [`engine/virtax.py`](../turning_point/engine/virtax.py), loop: [`solve.py`](../turning_point/solve.py). Copies of copies kept every mark down to 72 levels: [results/depth.md](../results/depth.md).

**2. How do you know that two machines you merge are really equal?**
We do not know it. We compare a description of the state that we wrote. So for a sample of merges, half of them through a power cut, we enter the position the other way, make every move there too, and count differences: 0 of 1,260 in the fourteen incidents of our own ([evidence](evidence.md#the-incidents-of-our-own)). A sample can find a mistake and cannot rule one out. In incidents by strangers it did find some: 15 differences in [4 of 26 labs](../incidents/others/COURSE.md#where-the-audit-disagreed), and 4 rejected tables of [one MySQL incident](../incidents/others/README.md). Now such a position stays open, and we work backwards again without it. An earlier version left power cuts out of this check; a reviewer noticed.

**3. Is your "copy of the disk" fair, or a straw man?**
It is the same point's own disk, flushed first, started again with the same image settings. Only the memory is missing. The services are not told, as with a plain disk snapshot of a running machine. If they are stopped politely before the copy, two of our own kinds of problem do not mislead at all: [follow-up question 2](follow-up.md). For the incidents in public software we have not tested polite stops.

**4. Do the results depend on the copying itself?**
**Once they did.** Virtax gives every copy a new name, and restic decides by that name whether a lock is left over. So a whole copy said that `unlock` changes nothing, while on the original it solves the incident ([what happened](what-a-copy-changes.md)). No other incident here reads the name. For three of the others we tried the advice on fresh machines that were never captured, and they ended as the tables say, [55 of 55](https://github.com/PDGamerSG/turning-point/actions/runs/52862958078). "No sequence wins" cannot be tested that way in reasonable time, and rests on the solver.

**5. Did you pick incidents in which you win?**
We or our test users, who were AI agents, arranged all but four of them and [one course](../incidents/others/COURSE.md), and most were chosen because memory matters in them. Two controls have their fault on the disk ([`wrong_config`](../results/tables), [etcd](../incidents/etcd/README.md)), and most live incidents have a dead twin where the disk copy is right. Redis, Mosquitto, `postgres-which-session` and `poison_job` have none. We cannot say how often real incidents are of the losing kind. One incident, [restic](../incidents/restic/README.md), is rebuilt from what a user reported. The other public reports, and how badly some fit, are in [real-incidents.md](real-incidents.md).

**6. Would a look at the live machine not do?**
Often, yes. In the forgotten delete, the full list of sessions shows it to anybody who looks and understands it. Two published queries for who blocks whom [come back empty](blocking-queries.md) there. We tried it with a small model: with a list that fits into what it can read, it lost 1 of 20 attempts without any gate, with a list that was cut in the middle 6 of 20 ([trial](agents-with-a-gate.md)). We ran the standard commands on every live incident of ours: in five of the seven in public software with something at risk in memory they show it, in two they only hint at it ([table, graded by us](would-a-look-do.md)). The tool is for the case in which nobody looked, or did not see what follows from it. A rehearsal on a disk copy gives a reason *not* to look: it passes.

**7. What does it need from me, and what if I get it wrong?**
A list of commands, a check that says "solved", and a command that prints everything that can still matter. If that leaves something out, different machines count as one and a verdict can be wrong. The audits show this only in samples. That is the weakest point of the older solver.

The [learner](learned-states.md) needs no such description: only the commands, the check, and a signal when work has stopped. In [two live clusters that look the same](learned-states.md#the-same-test-with-exactly-one-writer) it saw nothing but "solved" or "not solved". What is left to get wrong is the check itself, and one condition that no test can prove: the machine is deterministic, and has at most one state more than were found. If the repair works once in a hundred times by chance, two repeats will mostly not notice.

**8. How does it scale?**
With the number of different states times the number of commands. The learner pays more, because it tests what it cannot see: about 4,800 copied machines and an hour for two groups of three machines with four states and two. 96 of our incidents took 75,132 machines and 13.4 hours of free runner time ([cost.md](cost.md)). Our largest has 96 states and 20 commands. We have not tried a system with thousands of states, and nothing with more than three machines. One incident by strangers was already [too much for a free runner](../incidents/others/README.md): with ten commands it ended after five hours without an answer.

**9. What limits it on Virtax?**
With default settings a 16 GB runner gave 40 copies of 384 MiB, because Virtax promises no more memory than there is; 12 GB were still free. One more copy costs about 22 MiB. The first copy of a deep point pays about 35 MiB for each level until layers are merged near level 32. With `overcommit = 8` we opened 332, but would not work there. All in [results/depth.md](../results/depth.md). On one Intel runner copies ended by themselves. It looks like issue 3000, and **we do not know** whether it is.

**10. Does training on such copies make a better model?**
In our exam, yes: 152 against 102 of 168 problems ([all scores](evidence.md#the-exam)). The [plan](exam-plan.md), [what each outcome would mean](exam-result.md) and [the weak points](exam-addendum.md) were written before any score was opened. **It held only for kinds of problem the students had practised** (95 against 48 of 96). In three new kinds it was 57 against 54 of 72, and that may be chance. Trained again from another start it was 144 against 91 ([the repeat](follow-up.md#3-does-the-result-repeat)). Two pairs of one small model do not show that full copies train better agents in general.
