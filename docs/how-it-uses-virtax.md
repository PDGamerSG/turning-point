# How it uses Virtax

All calls are in [`turning_point/engine/virtax.py`](../turning_point/engine/virtax.py). The solver is [`turning_point/solve.py`](../turning_point/solve.py).

- **A point for every position.** When a machine reaches a state for the first time, we flush its files, pause it, and capture a point: memory, processes and disk of one instant.
- **Copies of copies.** Each command runs in a new machine, started from that point and from its own copy of the point's disk. New positions found there are captured and copied in turn. No path is replayed: the first machine is armed once, saved and closed.
- **Several machines at one instant.** [`group.py`](../turning_point/engine/group.py) pauses all machines of a group and only then captures any. A copy of the group gets one new network. The machines talk over VXLAN inside the guests, so their addresses and open connections are part of the memory, and only the way to each other is set anew. No machine of a copy runs before all of them are there. Each can keep its memory or start from its disk. [What it found](../incidents/failover/README.md).
- **A copy of the network, with a patch.** With [our second patch](../virtax-patch/README.md#a-copied-network-keeps-its-addresses) each copy keeps the addresses of the original group without installing an overlay. The machines can use different OCI images with `sh` and `timeout`. [`apart.py`](../turning_point/engine/apart.py) pauses the originals until all captures are ready. Only `--compare` runs the `state` command on them.
- **Files-only control from the same frozen disk.** For the power cut we copy the same disk of the same point, but start the machine from the disk alone, with the same image settings. The two kinds of copy differ only in what was in memory. Files were flushed first, but the services were not told. That is a plain copy of the disk, not a polite stop.
- **Grading in a throwaway copy.** The grader tries the service once more and so changes the machine. It only ever gets a copy.
- **Holding a machine while a model thinks.** When the student model works on a machine, the machine is paused until the next command is there. Its services do not run ahead of a slow model.
- **An audit of the merges.** Merging is only right if our description of a state leaves nothing out. So for a sample of merges we enter the position by the other path, grade it, make every move there too, the power cut included, and count results that differ from the table. If something differs, that position stays open, and we work backwards again without it. Most published tables are older than these two rules.
- **An audit of the losses.** That a position is beyond repair is a rule we wrote. So we run every command from every such position on real copies, and check that the result is still beyond repair. This tests the rule one command deep.
- **Measured underneath.** One more copy takes about 22 MiB. Copies of copies kept every mark down to 72 levels. Given 60 times from the same moment, 196 commands always ended in the same state: 0 of 13,440 copies differed. And by killing chosen services we found whose memory decides: in 9 of 19 incidents it is that of one single service. All in [results/depth.md](../results/depth.md).
- **Cost.** 96 incidents took 75,132 machines and 13.4 hours of free runner time, 0.6 s for each machine: [docs/cost.md](cost.md).
- **A gate for agents.** [`gate.py`](../turning_point/gate.py) captures the machine an agent works on before each command, tries the command in a whole copy, and solves what follows from it. What it did in 280 counted attempts, beside 200 without it: [agents-with-a-gate.md](agents-with-a-gate.md).
- **Clean-up.** Every machine, point, disk, network and registry sign-in carries the label of its run. At the end we sweep by that label until a sweep finds nothing, so a half-made copy is removed too.

A failed Virtax call is "no result". It is tried again, and if it keeps failing the position is marked open, never lost. If only the power cut keeps failing, the position keeps its verdict, and the table counts as not complete.

## What we learned about Virtax

Measured on free GitHub runners with 4 processors and 16 GB, Virtax 0.1.28. The runs are listed in [results/depth.md](../results/depth.md).

- **A capture takes 2 ms**, and one more copy of a 384 MiB machine about 22 MiB, beside 215 MiB that all copies share.
- **A copy of a copy of a copy holds.** At depth 72 both copies had every mark of every level, in memory and on disk, in all six jobs.
- **The same command from the same instant ends the same way.** 0 of 13,440 copies differed in our own incidents. In Graphile Worker we saw one race, in incidents by strangers several ([limits](limits.md)).
- **The first copy of a deep point is not cheap.** It pays about 35 MiB for each level below it, until Virtax merges the layers near level 32. The setting `longest = 8` does not shorten a tree that keeps its points; we read the reason in the source and did not try other settings.
- **Many small copies are limited by the promise, not by the memory.** With default settings a runner gave 40 copies, because Virtax promises no more memory than there is, while 12 GB were still free. With `overcommit = 8` it was 332, too slow to work with.
- **One thing we cannot explain.** On one runner with an Intel Xeon 6975P-C, copies stopped answering, and one that we asked was in the phase `stopped` although nobody had stopped it. It looks like the known Virtax issue 3000 on nested Intel. We have not confirmed that: our log did not keep the reason, and it did not come back on the other processors we got.
