# Incidents written by others

A fair objection to our other incidents: we arranged them ourselves. The three here were written by other people, for courses. **The fault, the check that says "solved" and the reference solution are the authors', unchanged.** We did not know the incidents before, and we do not know the authors. Ours are the list of commands, the look at the state, and the machine around it.

We also ran [a whole course of 26 labs](COURSE.md), each with the same four choices. The third incident here is one of them.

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
| 03-metadata-lock | [solved](https://github.com/PDGamerSG/turning-point/actions/runs/53033871091): 12 states, 153 machines, **no command loses** | 6 states entered another way, 42 commands compared, 0 differences |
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

**Our audit rejected three later runs.** Of 14 runs that kept a table, 11 had no difference, the one above among them. In [one](https://github.com/PDGamerSG/turning-point/actions/runs/53120726543), [another](https://github.com/PDGamerSG/turning-point/actions/runs/53125550591) and [a third](https://github.com/PDGamerSG/turning-point/actions/runs/53130920075), all on 1 January, one state that had passed the authors' check failed it when it was entered another way. In the first two the verdicts were the same as above. Before the third we had made our rule stricter: whatever rests on such a state is not answered. So there the authors' solution was still SAFE, and "kill the migration" and "restart the databases" became UNKNOWN. All three runs count as no answer.

We think we know why. The check asks whether the connection that held the lock is gone, by its number. MySQL counts its connections from the start again after a restart. So the check's own connection can get that number, and is then taken for the old one. On a plain MySQL 8.4 we saw just that, in one of 60 questions after a restart. All three states that failed come after a restart of the databases. The runs did not keep what the check printed, so we cannot prove it. The restart is our addition to the list, and the authors' solution needs none. Our look at the state does not show this counter.

**Prediction before the next five runs.** I expect 12 settled states. The old number should be in use while the report is open. After a restart it should pass as the lab settles. I expect SAFE for "kill the root blocker" and "kill every blocker of the list". I expect WIN KEPT for "kill the migration" and "restart the databases". These two depend on a restart and could turn UNKNOWN. I expect NO EFFECT for "run the migration again, with a guard" and for the wait. Killing every blocker still races the migration.

### 07-disk-full-nothing-there

| First command | On the live machine | As predicted |
|---|---|---|
| empty the deleted file through the worker (the authors' solution) | **solves it** | yes |
| kill the worker, restart the worker, restart the server | **DANGER: no listed command helps any more** | yes |
| wait 25 seconds | no effect | yes |

This danger is no discovery. The ticket says "do not restart or kill it", and the authors' check asks for the same process number. The tool found by trying what they know. It also found that a restart does not even free the disk: the worker writes its 56 MB again, although the authors' `solution.md` says that restarting frees the space.

**A copy of the disk alone** recommends nothing. The full disk and the worker exist only in memory, so after a power cut there is no way left to pass the check. [The table](../../results/others/disk-full.json).

We ran this one twice. In the [first run](https://github.com/PDGamerSG/turning-point/actions/runs/53034220509) one state stayed open, because our own look at the state asked a server that was still starting. Now it waits for the start. No command was changed, and the verdicts of both runs are the same.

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
