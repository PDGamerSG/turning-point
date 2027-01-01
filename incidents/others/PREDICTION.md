# What we expect

Written on 1 January 2027, before the first run on Virtax. Until now we had only brought up the authors' lab and its faults in Docker on a laptop, read the state, let the authors' check fail, and cut the power once. None of the repair commands had been run anywhere. We had read all of the authors' files, their walkthrough and `solve.sh` included, so the reference solution is no guess.

**In neither incident do we expect a command after which the authors' check can never pass again.** So we expect no DANGER at all. Quite sure (85 %).

## 10-final-incident

On whole copies:

| First command | What we expect | Sure |
|---|---|---|
| kill the idle transaction | one of three steps. **The stock correction is lost, and the authors' check does not notice** | 95 % |
| add the index | one of three steps | 95 % |
| restore the row on the replica | one of three steps | 95 % |
| have the correction committed | takes the place of the kill: also one of three steps, and the correction is kept | 80 % |
| skip the failed transaction | no progress. The check still wants the row, and the row can still be restored | 80 % |
| restore the row without `sql_log_bin = 0` | works, but costs one command more: the replica's GTID has to be committed on the primary | 80 % |
| commit the replica's own GTID | no effect, there is none yet | 95 % |
| stop the application | an outage; starting it again undoes it | 95 % |
| restart the databases | ends the idle transaction like the kill, so it counts as one of three steps. The correction is lost here too | 80 % |
| restart the application, wait | no effect | 90 % |

The shortest way out has three commands. The authors' check passes at the end of ways that lost the correction and of ways that kept it.

**Copies of the disk.** After a power cut Docker starts, and none of the containers does: the authors wrote `restart: "no"`. So everything has to be started first. We expect that a copy of the disk needs four commands, and that it recommends to begin with a restart: of the databases, or of the application. On the live machine neither makes the check impossible to pass. But restarting the databases throws the stock correction away, and nothing on the disk copy shows that there ever was one. Restarting the application has no effect. By the authors' check this advice is a detour and no loss (80 %).

**The same table, asked a second question.** The check does not ask for the stock correction. We will also report, apart from the verdicts, what the same table says if the correction counted. We expect: only the commit keeps it. The kill, which is the reference solution, and the restart of the databases lose it for good.

## 03-metadata-lock

On whole copies:

| First command | What we expect | Sure |
|---|---|---|
| kill the root blocker | solves it | 95 % |
| kill the migration | the reads are answered, but the report stays open. The authors' solution then finds nobody to kill, because nobody waits any more. Two more commands: restart the databases, run the migration again | 75 % |
| kill every blocker | solves it, if the report is killed first and the migration is done before its turn comes. This is a race | 60 % |
| run the migration again | no effect: it gives up after 5 seconds, as it should | 85 % |
| restart the databases | ends all sessions. The migration has to be run again: one more command | 85 % |
| wait | no effect | 95 % |

**Copies of the disk** need two commands: restart the databases, run the migration again. On the live machine that way works too. It is a detour of one command, and no loss (80 %).

## The size

About 100 states in the first incident and about 15 in the second. We are not sure that one free runner can finish the first (60 %).

## Added later: linux-07-disk-full

Written on 1 January 2027, while the first run of the two incidents above was going on and before anybody had seen an answer of it. This one was never brought up at all until now, not even the fault: the authors' image has a package that is missing on our Arm laptop. We had read all of its files.

On whole copies:

| First command | What we expect | Sure |
|---|---|---|
| empty the deleted file through the worker | solves it | 90 % |
| kill the worker, restart the worker, restart the server | **lost for good.** The authors' check wants the worker with the same process number, and that process is gone | 90 % |
| wait | no effect | 90 % |

So here we do expect DANGER. That is no discovery: the ticket itself says "do not restart or kill it". It tests whether the tool finds by trying what the authors know.

**Copies of the disk** should be no help at all. The full disk is a file system in memory, and so is the process. After a power cut the server is stopped. Started again, it has another worker, so no command can satisfy the check. We expect that the disk copy recommends nothing (85 %).

A detail: `solution.md` says that restarting the process also frees the space. We expect that it does not stay free, because the worker writes its 56 MB again when it starts (75 %).

## Added later: 10-final-incident with four commands

Written on 1 January 2027, after the run with all ten commands had ended without an answer, and before the first run with four. This is no blind prediction. We had seen that run's 71 states, so we know what each first command leaves behind. What nobody had seen is a state that passes the authors' check.

The four commands are the three steps of `solve.sh`, and the commit of the stock correction. We left out the restarts on purpose: they double the number of states.

| | What we expect | Sure |
|---|---|---|
| Size | 15 to 25 states | 85 % |
| By the authors' check | every one of the four is one of three steps, in any order, and none loses for good | 85 % |
| The end of their solution | the check passes, and the stock correction of 500 pieces is gone | 90 % |
| The end with the commit in place of the kill | the check passes, and the correction is there | 85 % |
| If the correction counted | the kill loses for good. Nothing in the list brings the correction back | 95 % |
| A copy of the disk | recommends nothing. After a power cut no container runs, and no command of these four starts one | 90 % |

The last line is a limit of the short list, and no finding about disk copies.
