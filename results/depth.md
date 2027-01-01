# What the machinery under a solved incident does

Three questions about the tree of live machines that the solver works on: what it costs, whether a command does the same thing every time, and whose memory decides. Virtax 0.1.28 on free GitHub runners (4 processors, 16 GB), 30 December 2026. No language model takes part. What a whole incident costs is in [docs/cost.md](../docs/cost.md).

| Run | Commit | What it holds |
|---|---|---|
| [A](https://github.com/PDGamerSG/turning-point/actions/runs/52840150269) | `1c133c9` | three cost jobs, all noise jobs, 13 blamed incidents. Shown as cancelled: we stopped its last two blame jobs, see "Whose memory decides" |
| [B](https://github.com/PDGamerSG/turning-point/actions/runs/52853527538) | `4ab321a` | three cost jobs again, with the final script |
| [C](https://github.com/PDGamerSG/turning-point/actions/runs/52853541794) | `4ab321a` | 6 blamed incidents |
| [D](https://github.com/PDGamerSG/turning-point/actions/runs/52837374085) | `d2a0597` | an earlier cost run, used here for two results: the Intel 8573C row and `keep = "2GiB"`. Shown as cancelled |

The numbers are in the artifacts of each run. To repeat them, use the `depth` workflow with `part` set to `cost`, `noise` or `blame`, or run the commands below on a machine prepared with `scripts/room-image.sh` and `scripts/install-virtax.sh`.

## What a copy costs

    uv run python scripts/tree.py cost --label default --depths 1 4 8 16 32 48 72

One practice room with Postgres and two services (384 MiB, one processor) is saved once, with a half-finished job in memory. A copy counts as answering when a program inside tells where that job stands. Ranges are over the six cost jobs of runs A and B; for each job we take the median of three rounds. "Memory" is what Virtax's own host module says it holds, shared pages counted once, and not what the machines were promised.

| | 1 copy | 8 at once | 32 at once |
|---|---|---|---|
| Asked to first answer, median copy | 0.37 to 0.55 s | 1.2 to 1.8 s | 5.6 to 8.8 s |
| the same, each copy on a network of its own | 0.40 to 0.57 s | 1.3 to 2.1 s | 6.1 to 9.5 s |
| Memory for each copy, shared part included | 235 to 238 MiB | 49 MiB | 29 MiB |
| Closed, and the host as it was before | 0.09 to 0.12 s | 0.15 to 0.20 s | 0.38 to 0.59 s |
| the same, with networks | 0.12 to 0.14 s | 0.25 to 0.40 s | 0.83 to 1.4 s |

- **One more copy takes about 22 MiB** (21.5 to 22.3) beside the 215 MiB that all copies share, and 64 MiB of the storage pool.
- **Capture takes 2 ms.** The saved point is ready after 0.2 to 1.5 s the first time, and after 0.05 to 0.23 s when the machine is saved again.
- **A private network** adds about 1 MiB and one network device. With egress off, a copy could not open a connection to 1.1.1.1:443. A second copy of the same moment, with egress on, could.
- **Nothing was left** after any round of the six jobs: no memory layer, machine process, network device or pool space.

## Copies of copies

At each level we open a copy, leave a mark in memory and on disk, restart a service, save, and close. Every moment is kept, as a search keeps them. At the depths below, two copies are opened on a host that runs no other machine.

| Depth | Memory of the first copy | Memory layers in the module | Memory of a second copy | First copy, asked to answer | Pool for all moments |
|---|---|---|---|---|---|
| 1 | 272 to 274 MiB | 3 | 22 MiB | 0.41 to 0.61 s | 0.25 GiB |
| 4 | 377 to 380 MiB | 6 | 22 MiB | 0.43 to 0.70 s | 1 GiB |
| 8 | 517 to 519 MiB | 10 | 22 to 23 MiB | 0.47 to 0.76 s | 2 GiB |
| 16 | 800 to 805 MiB | 18 | 22 to 27 MiB | 0.52 to 0.86 s | 4 GiB |
| 32 | 275 to 283 MiB | 3 | 22 to 27 MiB | 0.45 to 0.67 s | 8.3 GiB |
| 48 | 845 to 858 MiB | 19 | 22 to 29 MiB | 0.55 to 0.82 s | 12.3 GiB |
| 72 | 600 to 608 MiB | 12 | 22 to 23 MiB | 0.54 to 0.87 s | 18.5 GiB |

- In all six jobs both copies had every mark of every level, in memory and on disk, down to depth 72.
- **The first copy pays about 35 MiB for each level**, because it brings back every memory layer below it. This is the effect described in Virtax issue 2929. A second copy does not pay it again.
- **Near depth 32 the memory falls back.** The worker's log shows it merging 31 and 32 layers into one there, and again some 31 levels later. In the 0.1.28 source (`mergeable` in `worker/bin/src/work.rs`), layers that a saved point still names are only merged once 32 lie under a machine, half of the module's limit of 64. The documented setting `longest = 8` therefore does not shorten a search tree that keeps its points. We read this in the source and saw it in the log; we did not try other settings.
- One level (open, one command, save, close) takes 1.1 to 1.7 s at the median. Removing all 72 moments takes 0.07 to 0.5 s.

## What limits the number of copies

Copies are opened eight at a time until something says no. Then all are asked again at once.

| Worker setting | Open | What ended it | Answered when all were asked at once |
|---|---|---|---|
| default | 40 | Virtax: it may promise 1 times its memory | 40 (1.4 s) |
| `overcommit = 8` | 332 | Virtax: it may promise 8 times its memory | 325 (28 s) |
| the same, a network for each copy | 332 | the same | 3 (68 s) |
| `overcommit = 8`, `put_away` 25 GiB with `keep = "1GiB"` | 69 | Virtax: `keep` and the file together | 63 (121 s) |

Run B, on AMD EPYC 9V45 and, for `put_away`, 9V74. Run A gave 40 for the default too.

- **With the default, the limit is a promise and not memory:** 40 copies left 12 GB of the host free.
- **Beyond that the processors come first for us.** At 40 copies a new one answered in 1.5 s, at 320 in 5 s. With 332 on networks of their own, only 1.2 GB of the host was free, closing them took 93 s, and nearly all were too slow to answer together. We did not record why each one failed to answer. We would not run a search anywhere near there; the solver uses 8 to 12 copies at once.
- **`put_away` did not help these copies.** Its room is counted by the promised sizes, (1 + 25 GiB) / 384 MiB = 69, as in Virtax issue 3050. We set `keep` low on purpose, so these are numbers for copies that need more than `keep`: 0.8 GiB really went to disk, a new copy then took 11 to 13 s instead of about 2 s (over 80 s in run A), and some no longer answered in time. With `keep = "2GiB"` (run D) nothing was put away at all. We did not measure the default `keep`.

**Do not compare counts across processors.** GitHub hands out different ones.

| Processor | Setting | What happened |
|---|---|---|
| AMD EPYC 9V74 (run A) | default | 40 of 40 still answered, with and without networks |
| AMD EPYC 9V45 (run B) | `overcommit = 8` | 332 opened, none ended by itself |
| Intel Xeon 8573C (run D) | `overcommit = 8` | 229 opened and all still answered; our script then stopped at a failed answer, so this is no maximum |
| Intel Xeon 6975P-C (run A) | `overcommit = 8` | 87 opened, 48 still answered; with networks 42 of 127. About 11 GB was free |

## Does the same command always do the same?

    uv run python scripts/tree.py noise --copies 60

Every claim we make rests on this. From one saved moment, each command is given in 60 whole copies, and we compare the states they end in.

**0 of 13,440 copies ended in another state** (95% range 0% to 0.03%), and none failed to give a result. Run A: 14 incidents (all seven kinds, two seeds each), 196 commands, and for each incident also 60 copies with no command and 60 with a power cut. The order was shuffled, with 12 copies at a time.

"The same state" is by our own description (`opsroom/snapshot.py`): rows, what arrived at the partner, and what each service holds in memory. Clocks, process numbers and log text are left out on purpose. So this shows that the solver sees no noise. It does not show that the machines were equal bit by bit.

## Whose memory decides?

    uv run python scripts/blame.py --seeds 0:2

A files-only copy loses all memory at once, so it cannot tell which part mattered. Here we open whole copies and kill chosen services without a goodbye. Their memory is lost, and everything else lives on. We do this for every set of services, three times each. Each result is one more position in the solved table, so we know the best plan without that memory, and we can follow that plan on the real machine.

| Incident | Memory that decides | The plan without it, on the real machine | Files-only copies |
|---|---|---|---|
| `export_job` 1, 3 | the export service, alone | loses | give the same wrong plan |
| `unsent_buffer` 1 | the forwarder, alone | loses | give the same wrong plan |
| `sign_off` 1 | the mailing service, alone | loses | give the same wrong plan |
| `leader_lease` 0 | the old holder, alone | does not solve it, but it can still be solved | give the same wrong plan |
| `poison_job` 0 to 3 | the worker with the queue, alone | there seems to be no way out | see no way out either |
| `held_lock` 0 | the price service or Postgres: losing either is enough | does not solve it, but it can still be solved | give the same wrong plan |
| `held_lock` 1 | the price service, Postgres and the import service, each for itself | see below | need two of the losses together |
| `export_job` 0, 2, `unsent_buffer` 0, 2, `leader_lease` 1, `sign_off` 0, `wrong_config` 0, 1 | none | | are right |

- **In 9 of 19 incidents one service carries the decision.** Without its memory the best plan is wrong, and its memory alone is enough when that of all others is lost.
- **In 8 no memory matters**, not even all of it together. These are the incidents in which the work is already dead, and the control.
- **`held_lock` has no single carrier, because a transaction lives at both ends.** Killing the price service or killing Postgres ends the open price change just the same. In incident 1 either loss makes the problem look solved. Losing only the import service gives a plan that adds the delivery twice. The advice of files-only copies appears only when the import is lost together with one end of the transaction.
- All 197 sets ended in the same state all three times, and the solver's audits found no difference in these tables.

Run A holds `export_job`, `unsent_buffer`, `poison_job` and `wrong_config`, run C the others. In run A `leader_lease` gave no result: we read the state while a killed Postgres was still repairing its files. That was our fault. We stopped the run, corrected it, and solved `held_lock`, `leader_lease` and `sign_off` in run C.

We wrote these incidents. The table says which memory matters in them, not how often memory matters elsewhere.

## Faults in Virtax

In these runs we found none that we can prove, so there is no reproduction here. Later we found one in another place: [the device for names](../virtax-patch/README.md#how-a-copied-network-works).

One thing is unexplained. On the Intel Xeon 6975P-C runner, copies stopped answering, and one that we asked was in the phase `stopped` although nobody had stopped it. That looks like Virtax issue 3000, machines that stop by themselves on nested Intel on EC2, whose cause Virtax places below itself. **We have not confirmed that it is the same fault:** our log did not keep the reason. The script now asks the cluster why a copy ended, but run B got three AMD processors and lost no copy. Every job of ours now prints its processor, so that a lost copy can be traced.
