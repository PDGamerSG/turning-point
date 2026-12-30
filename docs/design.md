# Design

## The question

When something breaks in live software, the right action often depends on something that is only in memory: is the half-done work still alive? If it is, continue it. If it is dead, do it again. Mix them up and a customer is charged twice, or never served.

Many agent sandboxes save only files. Copy a machine that way and it boots again: the work is always dead. So:

> If you score an agent's choices in files-only copies, do you teach it the opposite of what is right?

We answer it in three stages:

1. **Labels.** The same instant, the same rival commands, the same grader, in both kinds of copy and on machines that were never copied. Done, see [results](../results/README.md).
2. **Tables.** Not two commands but all of them, from every state they can lead to. This is the core of the project.
3. **The lesson.** Teach the same small model from each kind of copy, and give every version the same exam.

## The solver

`turning_point/solve.py`. It knows nothing about the problems or about Virtax: it gets an `Incident` (how to arm, read, grade) and an `Engine` (how to start, save, copy).

1. **Arm.** Start one machine, wait until its services answer, cause the fault, check that it is there. This is position 0.
2. **Expand.** From each new position, run every command in a whole copy of its own. Also open one files-only copy: the power cut.
3. **Settle and read.** Wait until nothing goes on by itself, then read everything that can still matter.
4. **Merge.** Equal states are one position. The first machine to reach it is flushed, paused and saved as a point. Later ones are only recorded as another way in.
5. **Grade** each new position in a copy that is thrown away.
6. **Repeat** with the new positions, until there are none.
7. **Work backwards.** A position is won in 0 if it passes as it is, and won in N+1 if some command leads to one won in N.
8. **Audit** a sample of the merges.

What a position can be:

| Verdict | Meaning |
|---|---|
| won in N | N is the fewest commands of the list to a machine that passes |
| proven lost | No sequence of the commands wins, and nothing on the way was left untried |
| open | We did not follow it: a limit we set, a full table, or a machine that kept failing. A position that cannot be shown to win and can lead to an open one is open too |

Some positions are lost because of a fact that no command can undo, for example a partner who has received a file twice and keeps no way to give it back. These facts are written down per family in `problems/state.py`. We do not expand such positions, and the reason is kept with them.

### The state

The state is plain JSON, read by one command inside the machine (`rooms/ops/opsroom/snapshot.py`): which services run, what each holds in memory, the database rows the future depends on, and what the partner has received. Its SHA-256 is the position's fingerprint. Left out is only what no command, restart or grade depends on: process numbers, times, log text, and columns that are only ever shown.

The reader waits until two reads in a row agree and no service is busy. A machine that never settles is an error, not a position.

### The audit

If the state left out something that matters, two paths into one position would sooner or later act differently. So we take some merges at random, enter the position by the other path, run every command there, and compare where each one leads. The number of merges checked, commands compared and differences is saved in every table. `solve_job` and `play` fail if there is a difference. This is a sample: it can find a mistake, not rule one out.

### The power cut

A files-only copy uses the same frozen disk as the whole copies, with the same start settings and the ordinary start-up, after a flush. That is a fair crash recovery. Its position is expanded like any other, so the table holds what is truly best there. "Files-only advice" at a position is the best command of the position after the power cut:

| Advice | At the real position |
|---|---|
| keeps the win | all commands it calls best lead to positions that can still be won (or change nothing) |
| loses | all of them throw the win away |
| part right | some do |
| too early | the copy looks solved, the real machine is not |
| silent | the copy shows no way to win, although there is one |

We count only positions that can be reached without a power cut and where a win still needs a command. "Too early" is mostly harmless: a reboot starts services that somebody had stopped. We report it apart from "loses".

## Reading and replaying a table

`turning_point/play.py` prints a table as text and opens any position again. It does not trust the file: the verdicts are worked out again from the saved moves and grades. `--at N` arms a fresh machine and gives it the shortest known commands, with a power cut only for positions that need one. After every step the state's fingerprint must be the expected one. `--then` runs a command in a whole copy, looks its new state up in the table and grades that copy anew. So a table made from hundreds of short-lived copies can be checked on a machine that lived through the whole path.

## The incidents

Names, numbers and symptoms change with the seed. Each "continue or redo" problem has a **live** and a **dead** version. Seeds 2k and 2k+1 are always one of each. The agent is not told which one it has, but an honest status command shows it. So neither "always continue" nor "always redo" can win.

| Family | Live state | A files-only copy shows | Used for |
|---|---|---|---|
| `export_job` | Progress of a payout, held by its worker | A dead job: sending it again looks right | practice, exam |
| `unsent_buffer` | Accepted records a forwarder has not sent | An empty buffer: resending looks right | practice, exam |
| `held_lock` | One forgotten and one legitimate open transaction | Neither: running the import again looks right | practice, exam |
| `poison_job` | Jobs waiting behind a bad one | Nothing left to save, so it teaches no lesson | exam only |
| `wrong_config` | None; the fault is in a file | The same: both kinds of copy must agree | practice, exam |
| `leader_lease` | Whether the present leader is alive | A dead leader: forcing the takeover looks right | exam only |
| `sign_off` | Whether a mailing still waits for its sign-off | Nobody waiting: launching it again looks right | exam only |

The solver can read the state of all but `sign_off`.

`wrong_config` is there to catch us out: its service reads the file again for every request, so memory never matters and whole copies must show no advantage.

The commands of an incident are the state-changing commands of its runbook with the problem's own values, wrong ones included, and stop, start, restart and reload of every service. Commands that only look are not in the list, because they lead back to the same position.

A family is accepted when, for 5 different seeds, the known-correct fix passes, doing nothing fails, and the rival action fails. The grader compares the end state with the problem's list, and reads what arrived outside from the partner's own journal, which the agent cannot change. Ways to cheat are part of the tests, and all must fail.

## The lesson

`teach.py` and `prepare.py`. The student, a small open model, makes its own attempts at solved incidents. Before each of its steps we read the machine's state and look its position up in the table. The table gives two next steps for the same conversation: the best command, and the best one according to files-only copies.

| Arm | What it learns from |
|---|---|
| `base` | nothing |
| `files` | the best command according to files-only copies |
| `whole` | the best command according to the table |

`files` and `whole` get exactly the same conversations, in the same number. Only the step to learn can differ. While the student cannot yet know which command is right, because it has not looked or has not seen a value the command needs, the lesson of both arms is the next look. Otherwise we would teach it to guess. Positions where either arm has nothing to teach are left out of both. We fine-tune one LoRA adapter per arm with equal settings. Only the action's own tokens count in the loss.

The exam uses seeds that practice never sees (from 10,000 up) and two families that practice never sees, on whole machines, the same problems for every arm. `whole` against `files` is the main comparison, with an exact paired test. We also report how often an agent looked before it acted, and whether its first move was the right one. We publish the result whichever way it goes.

## Parts

| Module | Job |
|---|---|
| `turning_point/engine` | Start a room, run a command, save a moment, open a copy, clean up. Virtax, Docker (no saving) and a toy for tests |
| `turning_point/problems`, `rooms/ops` | Make a problem from a family and a seed; cause it; read its state; grade it |
| `turning_point/solve.py`, `solve_job.py` | The solver, and a job that solves many incidents |
| `turning_point/play.py` | Read one table; open a position again |
| `turning_point/agent.py`, `model.py` | One command per turn, against a local open model |
| `turning_point/teach.py`, `prepare.py`, `dataset.py`, `train.py` | From tables and attempts to two adapters |
| `turning_point/exam.py`, `report.py`, `stats.py` | The exam and its comparison |

## Rules

- No output of a commercial model is used as training data. The student makes its own attempts, and the lessons come from the tables.
- A machine or model error is "no result", never "lost" and never "the agent failed".
- A machine is paused while the model thinks, so the world does not move on.
- A copy repeats random numbers that programs generate themselves (Virtax gives the kernel new ones). Attempts differ through the model's sampling.
- Everything runs on GitHub's free Linux machines and one laptop. No paid GPU, no private key.

## Limits

One small model, one kind of work, problems we wrote ourselves and chose because memory matters in them. A proof covers the listed commands and our description of the state, nothing beyond. We assume that a command does the same thing each time from the same state. For a pure code bug, saving files is enough.

## Prior work

- **Copy, act, merge.** [Parly](https://github.com/tinotendamaisiri/parly) forks a live Virtax machine for every action and merges branches that reach the same state. [CMC](https://www.usenix.org/legacy/events/osdi02/tech/musuvathi.html) did so with real C programs in 2002. We add grading, working backwards, the power cut and the audit.
- **Working backwards** is how chess endgame tables are made.
- **Judging a step by restarting from it.** [VinePPO](https://arxiv.org/abs/2410.01679) and the pivotal token search of [Phi-4](https://arxiv.org/abs/2412.08905) do it with text, [BPO](https://arxiv.org/abs/2607.14171) and [SPROUT](https://arxiv.org/abs/2610.14405) with sandboxes. [Interleave](https://github.com/justrach/hackerman) restarted agents from single steps in Virtax forks and trained a small model on the results of whole attempts. [Snapreacher](https://github.com/Lambersonistaken/snapreacher) restarts an agent from any step.
- **Fast saving and going back.** [DeltaBox](https://arxiv.org/abs/2605.22781).
- **What a snapshot must hold.** [Returning to Development States](https://arxiv.org/abs/2610.13841) reports that full sandbox snapshots help coding agents most when the progress lies outside the repository.
- **Many futures of one point.** [badluck](https://github.com/skillmerc/badluck) searches them for rare failures and repeats each one exactly.
