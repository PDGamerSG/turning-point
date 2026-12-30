# Turning Point

Turning Point solves a live incident completely. It starts from a real machine with a fault that exists partly in memory, such as a payout that stopped halfway. It tries every command of the runbook in its own whole [Virtax](https://virtax.dev) copy, treats copies that reached the same state as one position, grades each position in a throwaway copy, and then works backwards. Every position ends up as won in N commands, proven lost, or marked open where we chose not to look further. A files-only copy, which many agent sandboxes use, is one more move in the same table: the power is cut. So the table also shows where the command that looks best in files-only copies loses on the real machine. We use the tables to teach a small open model, and to measure what it learns when the copies forget the memory.

## One incident, solved

`export_job-1`: a file with claims has stopped at row 327 of 436. The run is still alive in the worker's memory. The insurer books every file it receives, so the file must arrive exactly once. This is part of what `turning_point.play` prints (4 of 14 positions):

```text
export_job-1: 14 positions, 11 can be won, 3 proven lost, 0 open
219 machines, 119 merges. Audit: 6 merges entered the other way, 66 commands compared, 0 different

  0  won in 1   <<< files-only advice loses
                  the start
       state      service claims, postgres: running
                  memory of claims (line): paused, request 8050, row 327, not sent
                  partner received 8044, 8047, 8048: once
       best       batches resume 8050 -> 1 | svc restart claims -> 1
       loses      batches resubmit 8050 -> 6 | batches resubmit 8047 -> 2
       files say  batches resubmit 8050 -> 6. LOSES: it throws the win away

  1  SOLVED
       reached by batches resume 8050
       changed    partner received 8050: once
                  gone: memory of claims (line): paused, request 8050, row 327, not sent
       best       nothing more to do
       loses      batches resubmit 8050 -> 6 | batches resubmit 8047 -> 2
       files say  solved, stop here. Right

  5  won in 1   (only after a power cut)
       reached by [power cut]
       changed    gone: memory of claims (line): paused, request 8050, row 327, not sent
       best       batches resubmit 8050 -> 1
       loses      batches resubmit 8047 -> 11
       files say  batches resubmit 8050 -> 1. This keeps the win

  6  PROVEN LOST: the partner has already received 8050 more than once
       reached by batches resubmit 8050
       changed    partner received 8050: twice
                  gone: memory of claims (line): paused, request 8050, row 327, not sent
```

`-> 6` means "leads to position 6". In a files-only copy (position 5) the run is gone, so sending the file again is right there. On the machine that was copied, the same command makes the insurer book the claims twice.

The table comes from [this public run](https://github.com/PDGamerSG/turning-point/actions/runs/52832863192) and is saved in [docs/example](docs/example/export_job-1.json). Reading all of it needs only [uv](https://docs.astral.sh/uv/), no Virtax:

```sh
uv run python -m turning_point.play --table docs/example/export_job-1.json
```

## Results so far

**Whole copies against files-only copies, without any AI.** Six kinds of problem, ten seeds each. Both rival commands were scored in whole copies and in files-only copies of the same instant, and on machines that were never copied. [Public run](https://github.com/PDGamerSG/turning-point/actions/runs/52769143045), [details and raw data](results/README.md).

| Work in question | Whole copies agree with the machine that was never copied | Files-only copies agree |
|---|---|---|
| still alive in memory (4 kinds) | 40 of 40 | 0 of 40 |
| already dead (the same 4 kinds) | 40 of 40 | 40 of 40 |
| waiting in memory behind a bad job | 20 of 20 | 10 of 20 |
| control: the fault is in a file | 20 of 20 | 20 of 20 |
| **all** | **120 of 120** | **70 of 120** |

We wrote these problems, and chose five of the six kinds because memory matters in them. The totals describe this set. They do not say how often files-only copies are wrong in general.

**Solved tables, all kinds.** *GAP: positions, machines, audited merges and files-only advice over all solved incidents. Not in `results/` yet.*

**Training.** *GAP: exam scores of the untrained model and of the models taught from whole and from files-only tables. No result yet. It will be published whichever way it goes.*

## How it uses Virtax

All calls are in [`turning_point/engine/virtax.py`](turning_point/engine/virtax.py). The solver is [`turning_point/solve.py`](turning_point/solve.py).

- **A point for every position.** When a machine reaches a state for the first time, we flush its files, pause it, and capture a point: memory, processes and disk of one instant.
- **Copies of copies.** Each command runs in a new machine, started from that point and from its own copy of the point's disk. New positions found there are captured and copied in turn. No path is replayed: the first machine is armed once, saved and closed.
- **Files-only control from the same frozen disk.** For the power cut we copy the same disk of the same point, but start the machine from the disk alone, with the same image settings. The two kinds of copy differ only in what was in memory. Because files were flushed first, this is a fair crash recovery.
- **Grading in a throwaway copy.** The grader tries the service once more and so changes the machine. It only ever gets a copy.
- **Holding a machine while a model thinks.** When the student model works on a machine, the machine is paused until the next command is there. Its services do not run ahead of a slow model.
- **An audit of the merges.** Merging is only right if our description of a state leaves nothing out. So for a sample of merges we enter the position by the other path, run every command there too, and count results that differ from the table.
- **Clean-up.** Every machine, point, disk and registry sign-in carries the label of its run. At the end we sweep by that label until a sweep finds nothing, so a half-made copy is removed too.

A failed Virtax call is "no result". It is tried again, and if it keeps failing the position is marked open, never lost.

## Run it

**Without a server, about five minutes.** Fork this repository, open Actions, allow workflows, choose **try** and press **Run workflow**. It needs no keys. Two free GitHub runners each install Virtax and build the room. One solves an incident whose work is still alive, the other one whose work is dead. Each then arms a fresh machine, checks that it is at the start position, and runs in separate copies the command that files-only copies recommend and the one the table recommends. The result is a table on the run's summary page.

**On your own Virtax.** Set `VIRTAX_API` and `VIRTAX_API_KEY`. The room is an OCI image that your workers must be able to pull. [`scripts/room-image.sh`](scripts/room-image.sh) builds it and serves it from a registry on a Linux machine with Docker:

```sh
uv sync --extra virtax
export GITHUB_ENV=$PWD/.env.room            # the script writes ROOM_IMAGE, ROOM_USER and ROOM_TOKEN there
./scripts/room-image.sh
set -a; . ./.env.room; set +a

uv run python -m turning_point.play --family export_job --seed 1 --out runs/play
uv run python -m turning_point.play --table runs/play/export_job-1.json --at 0 --then @files --then @best
uv run python -m turning_point.play --table runs/play/export_job-1.json --at 3 --then "svc status"
```

`--at N` arms a fresh machine, walks to position N by the shortest known commands, and compares the state's fingerprint after every step. Each `--then` runs in its own whole copy and shows before, after, the table's verdict and a fresh grade. The exit code is 1 if a machine did not do what the table says.

**Tests**, without Virtax: `uv run pytest`. With Docker, the room itself: `docker build -t turning-point-ops rooms/ops && uv run pytest -m docker`.

How it is built, and the rules of the comparison: [docs/design.md](docs/design.md).

## What is new, and what is not

Not new:

- **Forking a live machine for every action and merging equal states.** [Parly](https://github.com/tinotendamaisiri/parly), another entry in this hackathon, does exactly this for a simulated mix of ingredients. Skipping known states is older still: it is the standard method of model checking.
- **Working backwards from the end** is how chess endgame tables are made.
- **Restarting an agent from its middle to judge a step.** [VinePPO](https://arxiv.org/abs/2410.01679), the pivotal token search of [Phi-4](https://arxiv.org/abs/2412.08905), [BPO](https://arxiv.org/abs/2607.14171) and [SPROUT](https://arxiv.org/abs/2610.14405) do it for training. [DeltaBox](https://arxiv.org/abs/2605.22781) makes the saving and going back fast. In this hackathon, [Snapreacher](https://github.com/Lambersonistaken/snapreacher) restarts an agent from any step, and [Interleave](https://github.com/justrach/hackerman) restarted agents from single steps and trained a small model on hidden checks in Virtax forks.
- **Exploring many futures of one Virtax point.** [badluck](https://github.com/skillmerc/badluck) does it to find rare failures and repeat them exactly.

What we add, and have not found together elsewhere:

- incidents in running services solved to the end, with a proof for every position instead of an estimated chance;
- the files-only copy as a move in the same table, which gives the right command and the misleading one for the same position;
- an audit that enters merged positions by the other path and compares every command;
- lessons for a model that differ only in what the copy remembered.

## Limits

- "Proven" holds for the listed commands of the runbook, on our description of the state. The audit samples merges. It does not prove that the description is complete.
- We assume that a command does the same thing each time from the same state. A race inside a service would break that.
- We wrote the incidents, and their state is small enough to read in one command. A real system would need its own reader and its own list of commands.
- Some positions are left open on purpose, for example when more and more runs wait in one line.
- Files-only advice is not always wrong. If the work is already dead, both kinds of copy agree. For a pure code bug, saving files is enough.
- A files-only copy boots again, and that also starts services somebody had stopped. Such a copy can look solved when the original machine still needs a start command. We count these cases apart ("too early") and not as lost.

License: [Apache-2.0](LICENSE).
