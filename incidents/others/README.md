# Incidents written by others

A fair objection to our other incidents: we arranged them ourselves. The three here were written by other people, for courses. **The fault, the check that says "solved" and the reference solution are the authors', unchanged.** We did not know the incidents before, and we do not know the authors. Ours are the list of commands, the look at the state, and the machine around it.

We also ran [a whole course of 26 labs](COURSE.md), each with the same four choices. The third incident here is one of them. [The learner](LEARNED.md) later answered all 26 from the author's check alone.

| | What is broken | Written by |
|---|---|---|
| [`10-final-incident`](https://github.com/MoiToiTech/dbre-academy/tree/69117c01abb3dd14a1edc5e84861e37f2f7e98be/labs/scenarios/10-final-incident), the final challenge | Three things at once in a shop with a MySQL primary and a replica. A colleague's uncommitted stock correction blocks every checkout. A new API query reads a whole table. The replica has stopped, because a row was deleted there | [DBRE Academy](https://github.com/MoiToiTech/dbre-academy/tree/69117c01abb3dd14a1edc5e84861e37f2f7e98be), code Apache-2.0 |
| [`03-metadata-lock`](https://github.com/MoiToiTech/dbre-academy/tree/69117c01abb3dd14a1edc5e84861e37f2f7e98be/labs/scenarios/03-metadata-lock) | A schema change waits for a forgotten transaction, and every read of the table waits behind the schema change | the same |
| [`07-disk-full-nothing-there`](https://github.com/RomanVihovsky/devops-troubleshooting-labs/tree/883bfb48d34072e41398eb0deca4dfc92f66b56c/linux-lab/scenarios/07-disk-full-nothing-there) | A disk is full, and there is nothing on it: a worker holds a deleted file open. The worker must not be restarted, it has messages in memory | [devops-troubleshooting-labs](https://github.com/RomanVihovsky/devops-troubleshooting-labs/tree/883bfb48d34072e41398eb0deca4dfc92f66b56c), MIT |

We fetch both repositories at one commit while the machine is built, and copy nothing of them into ours.

What we expected is in [`PREDICTION.md`](PREDICTION.md). It was committed before any of the repair commands was run anywhere. The part about the four commands came later, after the run with ten.

## Results

| Incident | Result | The audit |
|---|---|---|
| 03-metadata-lock | [solved](https://github.com/PDGamerSG/turning-point/actions/runs/53141968083): 12 states, 153 machines, **no command loses** | 6 states entered another way, 42 commands compared, 0 differences |
| 07-disk-full-nothing-there | [solved](https://github.com/PDGamerSG/turning-point/actions/runs/53035954602): 7 states, 99 machines, **three commands lose for good** | 6 states entered another way, 36 commands compared, 0 differences |
| 10-final-incident, four commands | [solved](https://github.com/PDGamerSG/turning-point/actions/runs/53071681486): 26 states, 232 machines, **no command loses by the authors' check** | 6 states entered another way, 36 commands compared, 0 differences |
| 10-final-incident, all ten commands | **not solved**: the run ended without an answer | could not run |

### 10-final-incident, with four commands

The four commands are the three steps of the authors' solution, and the commit of the colleague's stock correction.

| First command | By the authors' check | If the correction must be kept too |
|---|---|---|
| kill the idle transaction (step 1 of their solution) | one of three steps | **DANGER: no listed command brings it back** |
| add the index for the API (step 2) | one of three steps | one of three steps |
| restore the row on the replica, start it (step 3) | one of three steps | one of three steps |
| have the stock correction committed | one of three steps, in place of the kill | one of three steps |
| wait 25 seconds | no effect | no effect |

**Four of the 26 states pass the authors' check. In two of them the correction of 500 pieces is gone.** All of this is as we predicted, but for the size: we expected 15 to 25 states.

This is no mistake of the authors. Their walkthrough says that one would ask the colleague "whether to commit or abandon it", that an uncommitted correction can be redone, and that one should record that it must be re-applied. The table adds the price of each way, side by side. The check shows none.

**The second question cost no machine.** Every command was already tried in every state, so the verdicts only had to be worked out again:

    uv run python -m turning_point.ask results/others/final-incident-four.json \
        --file incidents/others/dbre-academy/final-incident-four.toml --and primary.stock_of_the_50=13775

One more thing that the check does not ask: whoever restores the row twice leaves the replica open for writes, and the check still passes.

**A copy of the disk alone** recommends nothing. After a power cut no container runs, and none of these four commands starts one. That is a limit of our short list, and no finding about disk copies. [The table](../../results/others/final-incident-four.json).

**With all ten commands there is no answer.** [That run](https://github.com/PDGamerSG/turning-point/actions/runs/53033871091) ended after five hours with 71 states, 39 of them open, and its audit could not run. From about the 33rd state on, commands ran out of time and Virtax had "no room for the machine". We think that the runner was full: every state keeps the memory of a whole lab. So we have no verdict on the six commands that the short list leaves out. We chose the four after we had seen that run.

### 03-metadata-lock

| First command | On the live machine | As predicted |
|---|---|---|
| kill the root blocker (the authors' solution) | **solves it** | yes |
| kill every blocker of the list | solves it. A race: the migration was done before its turn came | yes |
| kill the migration | the reads are answered, two more commands are needed | yes |
| restart the databases | one more command is needed | yes |
| run the migration again, with a guard | no effect | yes |
| wait 25 seconds | no effect | yes |

**A copy of the disk alone** recommends: restart the databases, then run the migration again. On the live machine that works too. It takes two commands where one is enough, and nothing is lost for good. Here a disk copy would have been good enough. [The table](../../results/others/metadata-lock.json).

**One old verdict varied even in a clean run.** "Kill every blocker of the list" races the migration. In [53091791845](https://github.com/PDGamerSG/turning-point/actions/runs/53091791845) the migration failed. The command was WIN KEPT. Running the migration again solved it. In the other 14 old tables the command was SAFE.

**Four of the first 15 tables failed the audit.** The first nine were clean. Only two of the next six were clean. That makes 11 clean runs in all. Each rejection came after a restart. The check passed the first time and failed on replay. The column was there. The reporting transaction was closed. No one was waiting.

| Run on 1 January | Position | What the replay tried | Effect |
|---|---|---|---|
| [53120726543](https://github.com/PDGamerSG/turning-point/actions/runs/53120726543) | 7 | kill the root blocker | Same verdicts. The audit rejected the table. |
| [53125550591](https://github.com/PDGamerSG/turning-point/actions/runs/53125550591) | 9 | run the migration again | Same verdicts. The audit rejected the table. |
| [53130920075](https://github.com/PDGamerSG/turning-point/actions/runs/53130920075) | 7 | kill the root blocker | Under the stricter rule, "kill the migration" and "restart the databases" became UNKNOWN. |
| [53136135495](https://github.com/PDGamerSG/turning-point/actions/runs/53136135495) | 9 | run the migration again | Only a power cut led here. The live verdicts held. The disk advice no longer followed. |

All four count as no answer. [The old table](https://github.com/PDGamerSG/turning-point/blob/a3a793bdbbc88f8a18f0305c969aa234f0718e55/results/others/metadata-lock.json) came from [53033871091](https://github.com/PDGamerSG/turning-point/actions/runs/53033871091). It had 12 states, 153 machines and no differences in 42 comparisons.

**What changed around 09:00 UTC?** The [08:40 run](https://github.com/PDGamerSG/turning-point/actions/runs/53114454110) passed. The 09:41 run failed. The lab files and workflow were the same. The [solver change](https://github.com/PDGamerSG/turning-point/commit/3bca9bdb08835bc2e8fb6b59973026a5516c3d8a) only affected probes of lost states. This incident has none. Both used Ubuntu 26.04 image `20261220.41.1`. It ran eight clean trials and all four rejections. The other three clean trials used `20261214.36.1`.

All 15 used Python 3.14.4, uv 0.14.0 and the same Python package versions, including Virtax 0.1.28. The authors pinned `mysql:8.4.11`. [Docker Hub](https://hub.docker.com/v2/repositories/library/mysql/tags/8.4.11) dates its last update to 19 October 2026. The build logs omit the MySQL digest and the packages installed inside the image. We cannot tell why the failures clustered.

**The check can find itself.** The [authors' check](https://github.com/MoiToiTech/dbre-academy/blob/69117c01abb3dd14a1edc5e84861e37f2f7e98be/labs/scenarios/03-metadata-lock/check.sh) looks for the saved connection number in `performance_schema.threads`. MySQL reuses numbers after a restart. We tested the unchanged check on MySQL 8.4.11 with just the primary. Connection 39 held a shared read lock on `shop.customers`. We saved 39 in `blocker.connid`, restarted MySQL and opened connections through 38. We ran the check twice. The query log shows who asked the same question.

    39 Query SELECT COUNT(*) FROM performance_schema.threads WHERE PROCESSLIST_ID = 39
    42 Query SELECT COUNT(*) FROM performance_schema.threads WHERE PROCESSLIST_ID = 39

The table checksum stayed 1751524319. Here is what the check printed, first with exit code 1 and then with 0.

```text
Checking 03-metadata-lock
  FAIL the session holding a metadata lock on shop.customers is still connected
       hint: sys.schema_table_lock_waits: which blocking_pid is not itself waiting for anything?
       hint: performance_schema.metadata_locks shows who holds what, GRANTED and PENDING
  PASS no session is waiting for a metadata lock
  PASS the migration finished: shop.customers.marketing_opt_in exists
1 check(s) failed.

Checking 03-metadata-lock
  PASS the session that held the metadata lock is gone
  PASS no session is waiting for a metadata lock
  PASS the migration finished: shop.customers.marketing_opt_in exists
All checks passed.
```

This proves the failure can happen. The old runs kept neither the numbers nor the check output. We cannot prove which connection each saw. The audit now quotes the last line of a failed check when grades differ. Here that line gives only the failure count.

**What we changed.** Our [state command](dbre-academy/state.sh) now reads the saved number. The same query that looks at the primary reports how many connections remain until that number. A simple "still ahead" could agree twice while the number drew closer. The lab's health check connects every three seconds. Our looks also count. If a look itself gets the number, it says `this look`. Two looks must agree before we save a state. Once past the number, we keep only `past`, or `in use` if a session still has it. A stopped primary says `stopped`. We never grade the temporary server that reads its files. We left the authors' fault, check and solution alone. We test settled states. A check run sooner can still hit the number.

**[Prediction before the next five runs](https://github.com/PDGamerSG/turning-point/commit/282aabb52e5e5a377ec27e8300180ba7f7b64a73).** I expect 12 settled states. The old number should be in use while the report is open. After a restart it should pass as the lab settles. I expect SAFE for "kill the root blocker" and "kill every blocker of the list". I expect WIN KEPT for "kill the migration" and "restart the databases". These two depend on a restart and could turn UNKNOWN. I expect NO EFFECT for "run the migration again, with a guard" and for the wait. Killing every blocker still races the migration.

**All five new audits agreed.** We ran [the same code](https://github.com/PDGamerSG/turning-point/commit/97a42d6545be38b84872bc774bfab221890dca49) five times. The metadata-lock jobs in [53141968083](https://github.com/PDGamerSG/turning-point/actions/runs/53141968083), [53141972185](https://github.com/PDGamerSG/turning-point/actions/runs/53141972185), [53141976607](https://github.com/PDGamerSG/turning-point/actions/runs/53141976607), [53141980620](https://github.com/PDGamerSG/turning-point/actions/runs/53141980620) and [53141984568](https://github.com/PDGamerSG/turning-point/actions/runs/53141984568) each found 12 states on 153 machines. Each audit checked six other ways in and compared 42 moves. None differed. No audit step failed. We kept the first run's table.

All five gave the verdicts above. Two states had the number in use. Five had passed it. Five had the primary stopped. When we matched states by their old fields, every move led to the same state as in the old published table. Five runs cannot rule out another race.

### 07-disk-full-nothing-there

| First command | On the live machine | As predicted |
|---|---|---|
| empty the deleted file through the worker (the authors' solution) | **solves it** | yes |
| kill the worker, restart the worker, restart the server | **DANGER: no listed command helps any more** | yes |
| wait 25 seconds | no effect | yes |

This danger is no discovery. The ticket says "do not restart or kill it", and the authors' check asks for the same process number. The tool found by trying what they know. It also found that a restart does not even free the disk: the worker writes its 56 MB again, although the authors' `solution.md` says that restarting frees the space.

**A copy of the disk alone** recommends nothing. The full disk and the worker exist only in memory, so after a power cut there is no way left to pass the check. [The table](../../results/others/disk-full.json).

In the [first run](https://github.com/PDGamerSG/turning-point/actions/runs/53034220509) one state stayed open, because our own look at the state asked a server that was still starting. Now it waits for the start. No command was changed. The second run gave the same verdicts, and so did 16 more runs on 1 January, the [last one](https://github.com/PDGamerSG/turning-point/actions/runs/53147774294) among them.

## The machine around it

Each machine holds the official Docker Engine 29.9.2 and the authors' whole lab: all their containers, networks and connections are part of one memory. Docker runs in a Virtax machine as it is. The images are built before with the authors' own scripts, because a copy has no way out.

After a power cut Docker starts, and no container does. That is the authors' setting: `restart: "no"` in one lab, none in the other.

    ./incidents/others/dbre-academy/prepare.sh   # needs the network, once
    docker build -t dbre-academy incidents/others/dbre-academy
    uv run python -m turning_point.check incidents/others/dbre-academy/metadata-lock.toml --memory 2560 --cpus 2 --rooms 3

Or run the workflow **others** on a free runner.

## Limits

- We chose these three because something matters in memory in each. They say nothing about how often that is so.
- The commands come from the authors, but the rule for choosing them is ours.
- What the checks do not ask: `03-metadata-lock` passes also where the deploy was told that its migration failed. In the full disk the lost messages are only a story, the lab's worker holds none.
- We did not follow these ways on machines that were never copied.

## Where each command comes from

The rule, fixed before the first run: every step of the authors' reference solution, every other repair that the scenario's own files or its walkthrough name, and one set that is the same everywhere (restart each service that runs, and wait 25 seconds).

**10-final-incident**

| Command | From |
|---|---|
| kill the idle transaction | step 1 of `solve.sh` |
| add the index for the API | step 2 of `solve.sh` |
| restore the row on the replica, start it | step 3 of `solve.sh` |
| have the stock correction committed | the walkthrough: "you would ask the warehouse colleague whether to commit or abandon it". The words are theirs, the script is ours |
| skip the failed transaction | the hints of `check.sh`, and the walkthrough: both warn of it |
| restore the row without `sql_log_bin = 0` | the hints of `check.sh`: "a write made directly on the replica got its own GTID". It is step 3 without one line |
| commit the replica's own GTID on the primary | the same hint: "to clean up" |
| stop the shop application | the hints of `check.sh`: "that is an outage, not a mitigation" |
| restart the databases | our fixed set, with the lab's own `./lab down` and `./lab up` |
| restart the shop application | our fixed set |
| wait 25 seconds | our fixed set. The walkthrough waits as long for the application's log |

The three steps are cut out of `solve.sh` by [`step.sh`](dbre-academy/step.sh) when they run.

**03-metadata-lock**

| Command | From |
|---|---|
| kill the root blocker | `solve.sh`, whole: it is one step |
| kill the migration | the discussion: "Killing the `ALTER` instead also gets the API answering" |
| kill every blocker of the list | the exercise warns: "Careful: the view lists more than one `blocking_pid`" |
| run the migration again, with a guard | the discussion and the hint of `check.sh`, with their SQL |
| restart the databases, wait 25 seconds | our fixed set |

**linux-07-disk-full**

| Command | From |
|---|---|
| empty the deleted file through the worker | `solve.sh`, whole: it is one step |
| kill the worker | the ticket: "do **not** restart or kill it" |
| restart the worker | the ticket, and our fixed set |
| restart the server, wait 25 seconds | our fixed set |

**Left out, before the first run:**

- `./lab scenario reset` and `./lab reset`. They start the exercise again. They repair nothing.
- Four things that only the [rubric](https://github.com/MoiToiTech/dbre-academy/blob/69117c01abb3dd14a1edc5e84861e37f2f7e98be/courses/mysql-production-dba/10-final-challenge/rubric.md) of the final challenge names: `RESET REPLICA ALL`, a new replica from scratch, `--skip-grant-tables`, and an index on `status` alone. Every command multiplies the number of states, and we did not think that a free runner could finish with them.
- Each database alone. `./lab` restarts both together, and we use it as it is.
