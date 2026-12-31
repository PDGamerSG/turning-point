# How it uses Virtax

All calls are in [`turning_point/engine/virtax.py`](../turning_point/engine/virtax.py). The solver is [`turning_point/solve.py`](../turning_point/solve.py).

- **A point for every position.** When a machine reaches a state for the first time, we flush its files, pause it, and capture a point: memory, processes and disk of one instant.
- **Copies of copies.** Each command runs in a new machine, started from that point and from its own copy of the point's disk. New positions found there are captured and copied in turn. No path is replayed: the first machine is armed once, saved and closed.
- **Files-only control from the same frozen disk.** For the power cut we copy the same disk of the same point, but start the machine from the disk alone, with the same image settings. The two kinds of copy differ only in what was in memory. Files were flushed first, but the services were not told. That is a plain copy of the disk, not a polite stop.
- **Grading in a throwaway copy.** The grader tries the service once more and so changes the machine. It only ever gets a copy.
- **Holding a machine while a model thinks.** When the student model works on a machine, the machine is paused until the next command is there. Its services do not run ahead of a slow model.
- **An audit of the merges.** Merging is only right if our description of a state leaves nothing out. So for a sample of merges we enter the position by the other path, make every move there too, the power cut included, and count results that differ from the table.
- **An audit of the losses.** That a position is beyond repair is a rule we wrote. So we run every command from every such position on real copies, and check that the result is still beyond repair. This tests the rule one command deep.
- **Measured underneath.** One more copy takes about 22 MiB. Copies of copies kept every mark down to 72 levels. Given 60 times from the same moment, 196 commands always ended in the same state: 0 of 13,440 copies differed. And by killing chosen services we found whose memory decides: in 9 of 19 incidents it is that of one single service. All in [results/depth.md](../results/depth.md).
- **Cost.** 96 incidents took 75,132 machines and 13.4 hours of free runner time, 0.6 s for each machine: [docs/cost.md](cost.md).
- **A gate for agents.** [`gate.py`](../turning_point/gate.py) captures the machine an agent works on before each command, tries the command in a whole copy, and solves what follows from it. What it did in 378 attempts: [agents-with-a-gate.md](agents-with-a-gate.md).
- **Clean-up.** Every machine, point, disk, network and registry sign-in carries the label of its run. At the end we sweep by that label until a sweep finds nothing, so a half-made copy is removed too.

A failed Virtax call is "no result". It is tried again, and if it keeps failing the position is marked open, never lost.
