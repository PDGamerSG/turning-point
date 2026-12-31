# Turning Point

Turning Point maps a live incident **in copies**: every command you list, from every state that these commands lead to. It never acts on the original machine and repairs nothing by itself: it tells you which commands of your runbook solve the incident, which change nothing, and after which ones no listed command helps any more.

It starts from a real machine with a fault that exists partly in memory, such as a payout that stopped halfway. Every listed command is tried in its own whole [Virtax](https://virtax.dev) copy. Copies that reached the same state are treated as one position, each position is graded in a throwaway copy, and then the map is worked out backwards: won in N commands, lost, or left open. A copy of the disk alone is one more move in the same map, a power cut. So the map also shows where the command that looks best in copies of the disk loses on the real machine.

**What has a result, and what has not.** The maps and their audits are done. We are also training a small open model twice, once on lessons from whole copies and once on lessons from copies of the disk. **That part has no result yet.**

## The idea in one incident

Stock PostgreSQL 17. Last night's batch marked 40 of 436 orders as paid and is still waiting to be committed. Behind it hangs a `delete from orders`. Somebody typed it into the wrong window and closed the terminal, but the server has not noticed. How do you finish the batch?

| The same instant, tried in | commit the batch | end whoever waits, then commit |
|---|---|---|
| a whole copy: memory, processes and disk | **0 of 436 orders are left**, and no listed command brings them back | **solves it** |
| a copy of the disk alone | **solves it** | **solves it** |
| machines that were never copied | **0 of 436 orders are left**, [5 of 5](https://github.com/PDGamerSG/turning-point/actions/runs/52862958078) | **solves it**, 5 of 5 |

The waiting delete exists only in memory. So a rehearsal on a copy of the disk recommends exactly the command that sets it free. [Solved on real Virtax](https://github.com/PDGamerSG/turning-point/actions/runs/52860515954), [the incident](incidents/postgres-queue/README.md), and [what we expected, committed before anything was built](incidents/postgres-queue/PREDICTION.md).

**An operator?** [Check your own runbook](docs/your-own-incident.md): a template, and a first check that needs only Docker and takes a minute.

**Try it yourself:** open [`docs/view.html`](docs/view.html) from a clone, one file and no server, and give both copies the same command. Judges: [a two-minute and a ten-minute path](JUDGES.md).

**Software that is not ours.** We arranged these incidents. By the times of our own commits, each prediction in this table was written before its incident was built, or, for the two by test users, before its first test. Both were pushed together, so nobody else can check the order; what can be checked is that no solve on Virtax had run. Two of them were written by [test users who knew nothing of the project](docs/your-own-incident.md#has-a-stranger-managed-it), automated agents, and solved on Virtax at the first attempt ([Redis](https://github.com/PDGamerSG/turning-point/actions/runs/52873092333), [Mosquitto](https://github.com/PDGamerSG/turning-point/actions/runs/52874733019)).

| | A copy of the disk recommends | On the live machine | As predicted? |
|---|---|---|---|
| [PostgreSQL, a forgotten delete](incidents/postgres-queue/README.md) | commit the batch | **every order is lost** | yes |
| [Graphile Worker, a locked job](incidents/graphile-worker/README.md) | force-unlock the worker. [Its documentation](https://worker.graphile.org/docs/admin-functions) offers this for workers that are gone, and warns: not for live ones | **the partner gets the order twice** | yes |
| [Mosquitto, a new password](incidents/mosquitto/README.md), by a test user | send the orders again | **every order is booked twice** | yes |
| [Redis, every write refused](incidents/redis/README.md), by a test user | nothing. It looks healthy, and 36 orders are gone | a restart loses them, two other commands save all | yes |
| [etcd, out of space](incidents/etcd/README.md) | compact or disarm | the same: **the disk copy is right** | the advice yes, two details no |

The advice itself ends the same way without any copying: we armed fresh machines on Virtax, took no point of them, and gave each once what the table or the copy of the disk recommends. [55 of 55](https://github.com/PDGamerSG/turning-point/actions/runs/52862958078), on 11 routes, ended as the tables predict. This does not test that no other sequence wins; that rests on the solver.

**One run was inconclusive.** Graphile Worker with a live worker was solved three times. Two runs came out as above. [One](https://github.com/PDGamerSG/turning-point/actions/runs/52860182765) left force-unlock open: PostgreSQL would not start in most copies after a power cut, because our image could give its old process number to another program. The workflow showed that run as green, which was wrong. Image and workflow are repaired. In two repeats ([1](https://github.com/PDGamerSG/turning-point/actions/runs/52866656502), [2](https://github.com/PDGamerSG/turning-point/actions/runs/52866659475)) every incident of this page was solved again without a gap, and force-unlock lost both times.

These are mistakes of an operator, not faults of the software. PostgreSQL here has prepared transactions switched on; they are off by default, and few services use them. `client_connection_check_interval` is at its default of 0, so the server does not notice the closed terminal. Set to `1s` it did, in one trial by hand; it depends on the kernel reporting the closed connection. A `lock_timeout` or `statement_timeout`, both also off by default, would have ended the waiting delete as well. In the forgotten delete and in Graphile Worker the control with dead work turns out right on both kinds of copy. A look at the list of sessions shows the waiting delete, a backup would restore the orders, and a partner that recognises a repeated order would not pay twice. The scripts and the checks around the software are ours.

**What "proven lost" means here.** None of the listed commands, in any order and number, leads to a machine that passes. It holds for those commands, for positions that we did not leave open, and for machines at rest: we wait until nothing goes on by itself, and a machine that would heal later is not seen. It also rests on our description of the state and on our rules for what is beyond repair. Both are tested on real machines, not proven.

**What we claim.** On incidents we arranged ourselves, for people and agents that act on running services, choosing commands by plain copies of the disk can recommend exactly the command that loses: doing live work a second time, or setting something free that only waits in memory. This is not a claim about agent training in general, and not about systems that stop their services politely before they save the files (see [follow-up question 2](docs/follow-up.md)).

## Another example: the database is stuck, which session do you end?

Stock PostgreSQL 17, unchanged. The shop can save nothing. Its way is blocked by the session `payouts`. That one waits for `laptop`, a change somebody typed and never committed. What nobody sees in the list of sessions: `payouts` has already sent the money and is only booking it.

```
postgres-which-session: 8 positions, 138 machines

  DANGER    cancel what payouts is doing  no sequence of these commands wins any more
  DANGER    end payouts                   no sequence of these commands wins any more
  DANGER    end whoever blocks shop       no sequence of these commands wins any more
  NO EFFECT cancel what laptop is doing   changes nothing that the state shows
  SAFE      end laptop                    solves it
  DANGER    restart PostgreSQL            no sequence of these commands wins any more
  NO EFFECT run the payouts again         changes nothing that the state shows
  NO EFFECT wait                          changes nothing that the state shows

Shortest way out: end laptop

DANGER holds for these commands only, and as far as the state command tells. What it calls beyond repair was tested one command deep: 24 tries from 3 positions, 0 repaired it.
```

[Solved on real Virtax](https://github.com/PDGamerSG/turning-point/actions/runs/52840147037) from [one small file](incidents/postgres/incident.toml). Nobody told the solver that ending `payouts` is wrong: it tried every sequence and none came back from there. The payout script, the tables and the checks are ours, and the harm rests on a bank that acts on every order it gets. A copy of the disk alone gives no wrong advice here. It gives none, because nothing in it is waiting any more.

**Where a copy without the memory misleads.** The same database, another incident: a batch that books 436 lines waits behind a forgotten console. It is still alive.

| | Best first command | A copy of the disk alone recommends |
|---|---|---|
| [Batch alive](incidents/postgres/batch-live.toml) | end the console | **run the file again** |
| [Batch dead](incidents/postgres/batch-dead.toml) | end the console, or run the file again | run the file again |
| [Control: the same batch, its unfinished work kept on disk](incidents/postgres/batch-prepared.toml) | commit the prepared work | commit the prepared work |

On the live machine the wrong advice loses nothing by itself: the second batch only waits in line and can still be cancelled. But it sets a trap. After it, ending the console, which was the right command a moment ago, books 872 lines, and none of the listed commands takes that back. In the control only the place of the unfinished work differs, and both kinds of copy agree. One longer recipe wins whether the batch is alive or dead: end both sessions, then run the file. [Run](https://github.com/PDGamerSG/turning-point/actions/runs/52841604767), [tables](results/incidents/).

## One incident, solved

`export_job-1`: a file with claims has stopped at row 327 of 436. The run is still alive in the worker's memory. The insurer books every file it receives, so the file must arrive exactly once. The same instant again, for the two rival commands:

| The same instant, tried in | `batches resume 8050` | `batches resubmit 8050` |
|---|---|---|
| a whole copy: memory, processes and disk | **solves it** | the claims are booked twice, and no command takes that back |
| a copy of the disk alone | does nothing: the run is gone | **solves it** |
| the machine that was never copied | **solves it** | the claims are booked twice |


This is part of what `turning_point.play` prints (4 of 14 positions):

```text
export_job-1: 14 positions, 11 can be won, 3 proven lost, 0 open
263 machines, 119 merges. Audit: 6 merges entered the other way, 72 moves compared (6 of them power cuts), 0 different; 33 commands from 3 lost positions, 0 repaired one

  0  won in 1   <<< files-only advice loses
                  the start
       state      service claims, postgres: running
                  memory of claims (line): paused, request 8050, row 327, not sent
                  partner received 8044, 8047, 8048: once
       best       batches resume 8050 -> 2 | svc restart claims -> 2
       loses      batches resubmit 8050 -> 1 | batches resubmit 8047 -> 5
       files say  batches resubmit 8050 -> 1. LOSES: it throws the win away

  1  PROVEN LOST: the partner has already received 8050 more than once
       reached by batches resubmit 8050
       changed    partner received 8050: twice
                  gone: memory of claims (line): paused, request 8050, row 327, not sent

  2  SOLVED
       reached by batches resume 8050
       changed    partner received 8050: once
                  gone: memory of claims (line): paused, request 8050, row 327, not sent
       best       nothing more to do
       loses      batches resubmit 8050 -> 1 | batches resubmit 8047 -> 5
       files say  solved, stop here. Right

  6  won in 1   (only after a power cut)
       reached by [power cut]
       changed    gone: memory of claims (line): paused, request 8050, row 327, not sent
       best       batches resubmit 8050 -> 2
       loses      batches resubmit 8047 -> 11
       files say  batches resubmit 8050 -> 2. This keeps the win
```

`-> 1` means "leads to position 1". In a files-only copy (position 6) the run is gone, so sending the file again is right there. On the machine that was copied, the same command makes the insurer book the claims twice.

The table comes from [this public run](https://github.com/PDGamerSG/turning-point/actions/runs/52848155595) and is saved in [results/tables](results/tables/export_job-1.json). Reading all of it needs only [uv](https://docs.astral.sh/uv/), no Virtax:

```sh
uv run python -m turning_point.play --table results/tables/export_job-1.json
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

**Solved tables.** Fourteen incidents, two of each kind, solved in public runs ([six kinds](https://github.com/PDGamerSG/turning-point/actions/runs/52848155595), [`held_lock`](https://github.com/PDGamerSG/turning-point/actions/runs/52849841158)). Tables: [`results/tables/`](results/tables).

| | |
|---|---|
| Positions | 521: 407 can be won, 110 proven lost. 4 were left open on purpose, where more and more imports wait in one line. 35 can only be reached through a power cut |
| Machines | 10,923. Without merging equal states we estimate 963 million, and 17 billion more for `held_lock-0` alone |
| Audit of the merges | 84 merged positions entered the other way, half of them through a power cut. 1,176 commands and 84 power cuts compared, 0 different |
| Commands that seem to do nothing | 114 given three times in a row, 0 did something after all |
| Audit of the losses | 1,822 commands run from all 110 lost positions, 0 repaired one |
| Independent check | [`turning_point.paper`](turning_point/paper.py), a second model of the rules that shares no code with the room or the solver, agrees with every move. Its author also wrote the room, so it cannot find a misunderstanding they share |

The first official run left merges through a power cut out of its audit. A reviewer noticed. With the audit repaired, six kinds were solved again, and every table came out the same.

What does the best command according to a copy of the disk alone do on the real machine? At the start of each incident:

| Kind | Work still alive | Work already dead |
|---|---|---|
| `export_job`, `unsent_buffer` | **loses the incident** (2 of 2) | right (2 of 2) |
| `sign_off` | **may lose it**: of the commands it rates equally good, some lose | right |
| `leader_lease`, `held_lock` | wins, but takes longer (2 of 2) | right (2 of 2) |
| `poison_job` (the waiting jobs are only in memory) | has no advice (2 of 2) | |
| `wrong_config` (control: the fault is in a file) | right (2 of 2) | |

So the harm is real but specific: it needs unfinished work that lives only in memory, and a repetition that cannot be taken back. Over all 414 positions of the 25 published incidents, every loss had such work. That gives [a rule for operators: when is a copy of the disk enough?](docs/when-is-a-disk-copy-enough.md) Over the 351 positions that need no power cut to reach and where a command is still needed, files-only advice was as good as the table's in 49, wasted commands in 187, and said "solved, stop" too early in 101. In 6 it lost the incident, in 4 part of its advice did, and in 4 it had none. These are the kinds we wrote ourselves; the software of others is at the top of this page. `uv run python scripts/published_numbers.py` prints every number in these tables from the committed files.

**Two rules without thinking.** On the 168 problems of the exam, "always continue the work" passes 108 and "always do it again" passes 60 ([run](https://github.com/PDGamerSG/turning-point/actions/runs/52844811431), [answers](results/rules.jsonl)). The best fixed list of commands for each kind, the same whether the work is alive or dead, would pass 132 on paper. "Continue, and do it again only if the machine refuses" passes 144 ([run](https://github.com/PDGamerSG/turning-point/actions/runs/52856553927)) without ever asking for the state. So a student below that has not shown that it looks. We wrote this down before opening any student's score.

**Training.** The exam is fixed in [docs/exam-plan.md](docs/exam-plan.md), and [what each outcome would mean](docs/exam-result.md) was written before anybody opened a score, and so was [an addendum](docs/exam-addendum.md) that names the weak points of the exam. The untrained student has sat it, and we have not opened its scores. The trained ones have not.

## How it uses Virtax

All calls are in [`turning_point/engine/virtax.py`](turning_point/engine/virtax.py). The solver is [`turning_point/solve.py`](turning_point/solve.py).

- **A point for every position.** When a machine reaches a state for the first time, we flush its files, pause it, and capture a point: memory, processes and disk of one instant.
- **Copies of copies.** Each command runs in a new machine, started from that point and from its own copy of the point's disk. New positions found there are captured and copied in turn. No path is replayed: the first machine is armed once, saved and closed.
- **Files-only control from the same frozen disk.** For the power cut we copy the same disk of the same point, but start the machine from the disk alone, with the same image settings. The two kinds of copy differ only in what was in memory. Files were flushed first, but the services were not told. That is a plain copy of the disk, not a polite stop.
- **Grading in a throwaway copy.** The grader tries the service once more and so changes the machine. It only ever gets a copy.
- **Holding a machine while a model thinks.** When the student model works on a machine, the machine is paused until the next command is there. Its services do not run ahead of a slow model.
- **An audit of the merges.** Merging is only right if our description of a state leaves nothing out. So for a sample of merges we enter the position by the other path, make every move there too, the power cut included, and count results that differ from the table.
- **An audit of the losses.** That a position is beyond repair is a rule we wrote. So we run every command from every such position on real copies, and check that the result is still beyond repair. This tests the rule one command deep.
- **Measured underneath.** One more copy takes about 22 MiB. Copies of copies kept every mark down to 72 levels. Given 60 times from the same moment, 196 commands always ended in the same state: 0 of 13,440 copies differed. And by killing chosen services we found whose memory decides: in 9 of 19 incidents it is that of one single service. All in [results/depth.md](results/depth.md).
- **Cost.** 96 incidents took 75,132 machines and 13.4 hours of free runner time, 0.6 s for each machine: [docs/cost.md](docs/cost.md).
- **Clean-up.** Every machine, point, disk, network and registry sign-in carries the label of its run. At the end we sweep by that label until a sweep finds nothing, so a half-made copy is removed too.

A failed Virtax call is "no result". It is tried again, and if it keeps failing the position is marked open, never lost.

## Run it

**Without a server, about five minutes.** Fork this repository, open Actions, allow workflows, choose **try** and press **Run workflow**. It needs no keys. Two free GitHub runners each install Virtax and build the room. One solves an incident whose work is still alive, the other one whose work is dead. Each then arms a fresh machine, checks that it is at the start position, and runs in separate copies the command that files-only copies recommend and the one the table recommends. The result is a table on the run's summary page ([an example](https://github.com/PDGamerSG/turning-point/actions/runs/52838545579)).

**The incidents in public software, the same way.** Choose **incidents** and press **Run workflow**. Every file in [`incidents/`](incidents) is solved on a runner of its own, in about five minutes each (Graphile Worker needs about 35, because its wait takes 100 seconds), and its verdicts are on the run's summary page.

**On your own Virtax.** Set `VIRTAX_API` (a bare address such as `10.0.0.5`, without `http://`) and `VIRTAX_API_KEY`. The room is an OCI image that your workers must be able to pull. [`scripts/room-image.sh`](scripts/room-image.sh) builds it and serves it from a registry on a Linux machine with Docker:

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

## Check your own runbook

Proven on real Virtax in [this run](https://github.com/PDGamerSG/turning-point/actions/runs/52838754523), with the owner's side played by [`scripts/prove_check.py`](scripts/prove_check.py). A machine with an open network holds a half-done payment in the memory of a process:

```
half-paid: 4 positions, 34 machines
  SAFE      bash /srv/finish     solves it
  DANGER    bash /srv/pay-again  these commands cannot undo it: paid while the first payment was still alive
  NO EFFECT bash /srv/call-out   changes nothing that the state shows
Shortest way out: bash /srv/finish
```

`call-out` opens a connection to the internet. It works in the owner's machine and in none of the copies. Afterwards the machine was as before, nothing was left in the cluster, and the half-done payment still finished in it. That incident is a small one of our own on a stock Debian image.

**[Step by step, with a template and all entries of the file](docs/your-own-incident.md).** In short: `turning_point/check.py` solves an incident of yours and says which commands of your runbook are safe right now. You describe the incident in a file:

```toml
name = "stuck-queue"
image = "docker.io/library/debian:trixie-slim"  # not needed with --machine
user = "root"                                   # who gives the commands
ready = "test -e /run/ready"                    # succeeds when the machine is up
arm = ["..."]                                   # breaks it; not needed with --machine
moves = ["queue flush", "systemctl restart worker"]
state = "/opt/state.sh"                         # prints JSON: all that can still matter
passes = "/opt/solved.sh"                       # succeeds when the incident is solved
wait_seconds = 60                               # optional: also try doing nothing for a minute
```

```sh
uv run python -m turning_point.check incident.toml --docker        # only: is the file sound? Needs no Virtax
uv run python -m turning_point.check incident.toml                 # a broken machine made from the file
uv run python -m turning_point.check incident.toml --machine ID    # a running machine of yours, as it is now
```

For each command it prints `SAFE`, `WIN KEPT`, `NO EFFECT`, `DANGER` (a win was possible before it and is not after it) or `UNKNOWN`, with the reason, and then the shortest way out. The answer is as good as your `state` command: if that leaves something out, different machines count as one. The audits can show this, but only on samples.

What it does to your machine: it captures a point, which holds the machine still for a moment. It never pauses, stops, changes or removes it, and it runs no command in it. The one exception is `--compare`, which you have to ask for: it runs your `state` command there once, and refuses to answer if a first copy says something else.

Every copy of your machine gets its network devices on a private network of its own, with no way out. A command that pays or mails somebody reaches nobody. For the same reason a command that needs an outside service fails in the copies.

| Exit code | Meaning |
|---|---|
| 0 | no command is a `DANGER` right now (some may be `UNKNOWN`) |
| 1 | at least one command is |
| 2 | no answer: a mistake in the file, a failure, or an audit that could not be run or found the `state` command incomplete |
| 3 | Virtax's client is not installed: `uv sync --extra virtax` |

`--table FILE` saves the whole table, and `turning_point.play --table FILE` prints it as a map.

## What is new, and what is not

Our searches were broad but not complete. "We have not found" does not mean that it does not exist.

**Trying commands in copies of a broken machine** is not new.

- [Placebo](https://github.com/nsatoshie-afk/placebo), in this hackathon, tries small cures in whole copies of a stuck machine, compares them with an untreated copy, confirms the cure on fresh copies and applies it to the real machine. It also asks whether a reboot would have cured it. [vx-ramify](https://github.com/wellavelino/vx-ramify) does it for systems of several machines, rejects repairs that lose orders held in memory, and cuts the winning repair down to the fewest commands. Both act on the real machine. We do not. [Already](https://github.com/Modemola/Virtax) runs a command in a copy and, on a yes, lets the copy take the machine's place.
- [Parly](https://github.com/tinotendamaisiri/parly), also in this hackathon, forks a live machine for every action and merges branches that reach the same state, for a simulated mix of ingredients. [badluck](https://github.com/skillmerc/badluck) searches many futures of one point for rare failures and repeats them exactly.
- [FiSC](https://www.usenix.org/legacy/event/osdi04/tech/yang.html) (2004) ran a whole kernel this way: every operation from a restored copy, known states skipped, and recovery from the disk alone after a crash. It looked for bugs in file systems. [MaceMC](https://www.usenix.org/conference/nsdi-07/life-death-and-critical-transition-finding-liveness-bugs-systems-code) (2007) looked for the "critical transition", the step after which a system cannot recover. Our "proven lost" is that idea, computed on a small closed graph. Working backwards from the end is how chess endgame tables are made.

**Saving and copying live environments** is not new either. [Crab](https://arxiv.org/abs/2604.28138), [TimeTravelContainer](https://arxiv.org/abs/2611.32255), [PicoVMs](https://arxiv.org/abs/2612.16603) and [DeltaBox](https://arxiv.org/abs/2605.22781) make it fast. [StateFork](https://arxiv.org/abs/2609.38648) compared kinds of snapshot for an agent's tree search, and completed more tasks with the full session state than with container commits. That files alone are not always enough is measured: after one crash per task, Crab's authors got a correct recovery from chat and files in 28% and 42% of the Terminal-Bench runs of two agents, and in all runs when the processes were kept too. On SWE-bench, chat and files were always enough. That is about recovery on public tasks, and cannot be compared with our numbers.

Side by side with the first two, from their code: [docs/neighbours.md](docs/neighbours.md).

**Judging a step by what follows from it** is known from [VinePPO](https://arxiv.org/abs/2410.01679), the pivotal token search of [Phi-4](https://arxiv.org/abs/2412.08905), [BPO](https://arxiv.org/abs/2607.14171) and [SPROUT](https://arxiv.org/abs/2610.14405). In this hackathon, [Snapreacher](https://github.com/Lambersonistaken/snapreacher) restarts an agent from any step, and [Interleave](https://github.com/justrach/hackerman) restarted agents from single steps and trained a small model on hidden checks in Virtax forks.

**Benchmarks for operators** already grade what we grade. In 8 of the 41 tasks of [PEB](https://arxiv.org/abs/2612.37838) (22 December 2026), a restart or reload wipes out state that somebody set by hand on the running system. Models do worst there, with an average score of 0.15. [SREGym](https://github.com/SREGym/SREGym/pull/1062) has problems since October 2026 that fail an agent for missing and for duplicate deliveries. Both use far more realistic systems than ours. We have not found one that scores the same command from the same instant with and without the memory.

**Our training method is one round of [DAgger](https://arxiv.org/abs/1011.0686) with an exact planner as the teacher.** The student acts, and the table labels the states it visited. [Revisiting DAgger](https://arxiv.org/abs/2605.12913) does this for language agents with a larger model as the teacher, in several rounds. [CAST](https://arxiv.org/abs/2607.25308) asks exact game solvers about the states that a Qwen3-4B agent visited, and uses the values for reinforcement learning. [LEAP](https://arxiv.org/abs/2410.05434) limits a teacher that sees more than the student to advice the student can follow. We do the same: we teach a look until the student can know which command is right.

What we have not found elsewhere:

- one live position labelled twice, by whole copies and by files-only copies, for every command that can be given there;
- two students taught from the same conversations with the same settings, where the only difference is whether the teacher's copies kept the memory;
- a runbook solved to the shortest winning sequence on running services, with the audits above.

## Do sandboxes save only files?

Some do, some do not (documentation read on 31 December 2026). [Runloop](https://docs.runloop.ai/docs/devboxes/snapshots) has only disk snapshots, a [Fly Sprites](https://docs.fly.io/sprites/concepts/checkpoints.md) checkpoint "captures the filesystem, not memory", and [Vercel Sandbox](https://vercel.com/docs/sandbox/concepts/snapshots) saves the filesystem and ends running processes. [E2B](https://docs.e2b.dev/sandbox/filesystem-only-snapshots) keeps the memory by default and offers a files-only mode that boots again from the disk, which is what our power cut does. [Morph](https://cloud.morph.so/docs/documentation/instances/creating-snapshot), [boxd](https://docs.boxd.sh/guides/fork.md) and [Blaxel](https://docs.blaxel.ai/Sandboxes/Fork) (in private preview) copy memory and processes too. Among training systems, SPROUT saves only files and forbids background processes, so nothing alive can be lost. Our result matters where that is not possible, because the thing to repair is a running service.

## Limits

- "Proven" has the limits given at the top: the listed commands, positions not left open, machines at rest, and our description of the state. The audits are samples. They can find a mistake, not rule one out.
- We assume that a command does the same thing each time from the same state. In our own incidents 0 of 13,440 repeated copies ended otherwise ([results/depth.md](results/depth.md)), as far as our description of the state shows. A race in another service breaks that, and we have seen one: in [one repeat](https://github.com/PDGamerSG/turning-point/actions/runs/52866659475) of the live Graphile Worker incident, the 100 seconds of "wait" ended just before the partner had finished its orders. That gave 31 positions in place of 30. It happened where the incident was already lost, and no verdict changed. The other 17 of 18 repeated tables are the same as the published ones.
- We wrote the incidents. Their mechanisms are documented in public post-mortems, the exact incidents are ours, and for `sign_off` we found no report with its mechanism: [docs/real-incidents.md](docs/real-incidents.md).
- The state of our incidents is small enough to read in one command. A real system needs its own reader and its own list of commands.
- Some positions are left open on purpose, for example when more and more runs wait in one line.
- Files-only advice is not always wrong. If the work is already dead, both kinds of copy agree. For a pure code bug, saving files is enough.
- If services are stopped politely before the copy, two of our kinds of problem do not give the wrong advice at all: the stop itself finishes the work ([follow-up question 2](docs/follow-up.md)).
- A files-only copy boots again, and that also starts services somebody had stopped. Such a copy can look solved when the original machine still needs a start command. We count these cases apart ("too early") and not as lost.
- The exam has one model and one training run per arm.

## Made for this hackathon

Everything in this repository was written for it. The first commit is from 30 December 2026. Virtax, PostgreSQL, Graphile Worker, Node.js, etcd, Redis, Mosquitto, Qwen3-4B and llama.cpp are the work of others and are used unchanged.

License: [Apache-2.0](LICENSE).
