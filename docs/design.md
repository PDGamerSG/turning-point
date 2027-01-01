# Design

## The question

When something breaks in live software, the right action often depends on something that is only in memory: is the half-done work still alive? If it is, continue it. If it is dead, do it again. Mix them up and a customer is charged twice, or never served.

Some sandboxes for agents save only files ([which ones](what-is-new.md#do-sandboxes-save-only-files)). Copy a running machine that way and it boots again: the work is always dead. So:

> If you score an agent's choices in files-only copies, do you teach it the opposite of what is right?

The question is limited on purpose: plain copies of the disk, agents that act on running services, and incidents we wrote ourselves. Services that are stopped politely before the copy are another case, see [follow-up question 2](follow-up.md).

We answer it in three stages:

1. **Labels.** The same instant, the same rival commands, the same grader, in both kinds of copy and on machines that were never copied. Done, see [results](../results/README.md).
2. **Tables.** Not two commands but all of them, from every state they can lead to. This is the core of the project.
3. **The lesson.** Teach the same small model from each kind of copy, and give every version the same exam. The exam was fixed in [exam-plan.md](exam-plan.md). Done on 31 December 2026, see [the scores](evidence.md#the-exam).

## The solver

`turning_point/solve.py`. It knows nothing about the problems or about Virtax: it gets an `Incident` (how to arm, read, grade) and an `Engine` (how to start, save, copy).

1. **Arm.** Start one machine, wait until its services answer, cause the fault, check that it is there. This is position 0.
2. **Expand.** From each new position, run every command in a whole copy of its own. Also open one files-only copy: the power cut.
3. **Settle and read.** Wait until nothing goes on by itself, then read everything that can still matter.
4. **Merge.** Equal states are one position. The first machine to reach it is flushed, read again, paused and saved as a point. If the second reading differs from the first, we begin again, so the saved machine is the one that was described. Later ones are only recorded as another way in. With `probe` every machine is saved before the extra checks run.
5. **Grade** each new position in a copy that is thrown away.
6. **Repeat** with the new positions, until there are none.
7. **Work backwards.** A position is won in 0 if it passes as it is, and won in N+1 if some command leads to one won in N.
8. **Audit** a sample of the merges, and every position that is called beyond repair.

What a position can be:

| Verdict | Meaning |
|---|---|
| won in N | N is the fewest commands of the list to a machine that passes |
| proven lost | No sequence of the listed commands wins, and nothing on the way was left open |
| open | We did not follow it: a limit we set, a full table, a machine that kept failing, or an audit that disagreed. In the last three cases the whole table counts as not complete. If only the power cut failed, the position keeps its verdict, because no verdict on a command rests on that copy, but the table is still not complete. A position that cannot be shown to win and can lead to an open one is open too |

Some positions are lost because of a fact that no command can undo, for example a partner who has received a file twice and never gives anything back. These facts are written down per family in `problems/state.py`. We do not expand such positions, and the reason is kept with them.

"Proven" therefore has four conditions. It holds for the listed commands. It holds for positions that do not lead to an open one. It holds for machines at rest: we wait until nothing goes on by itself, so an incident that would heal later is not seen. And it holds as far as our description of the state and our rules for "beyond repair" are right. For an incident of your own, `check.py` can add waiting as a command (`wait_seconds`). Our own incidents do not have it.

### The state

The state is plain JSON, read by one command inside the machine (`rooms/ops/opsroom/snapshot.py`): which services run, what each holds in memory, the database rows the future depends on, and what the partner has received. Its SHA-256 is the position's fingerprint. Left out is only what no command, restart or grade depends on: process numbers, times, log text, and columns that are only ever shown.

The reader waits until two reads in a row agree and no service is busy. A machine that never settles is an error, not a position. Between the last look and the pause there is one call to Virtax. What a machine does by itself in that moment we would not see.

### The audits

If the state left out something that matters, two paths into one position would sooner or later act differently. So we take some merges at random, enter the position by the other path, and compare three things: the state on arrival, the grade, and where every move leads, the power cut included. A command that seems to do nothing at the start is given three times in one copy, and that copy is graded too. The tables of our own 14 incidents, the 11 in `results/incidents`, the failover and restic were audited before the grade was compared.

If the two copies disagree, the table says how each got there and what differed. We leave that position open. We keep its moves for replay and work backwards again without using them. If both copies pass as they are, the position is still won in zero commands. If their grades differ, we set the grade aside too. A command that depended on the position now gets `UNKNOWN` unless another way proves the answer. A difference at the start leaves every first command in doubt.

Older tables kept their answers even when the audit found a difference. They recorded only the count. When we print one of those tables, we say so.

The rules for "beyond repair" are ours too. So we also run every command from every such position, and grade the position itself. Each result must still be beyond repair by the same rule. This tests the rule one command deep, from every such position we found. That longer sequences cannot repair it either rests on the reason itself: the partner never gives back what it has received.

All counts are saved in the table. `solve_job`, `play` and `check` fail if there is a difference or a repair. We check only a sample of merges. A wrong merge can still go unnoticed.

### The power cut

A files-only copy uses the same frozen disk as the whole copies, with the same start settings and the ordinary start-up, after a flush. That is what a plain copy of the disk gives. The services are not told, so it is not a polite stop. Its position is expanded like any other, so the table holds what is truly best there. "Files-only advice" at a position is the best command of the position after the power cut:

| Advice | At the real position |
|---|---|
| as good as the best | all commands it calls best are among the best |
| detour | the win stays possible, but takes more commands than it had to |
| loses | all of them are proven to throw the win away |
| loses in part | some are proven to |
| not known | none is proven to, but one leads to an open position or could not be tried |
| too early | the copy looks solved, the real machine is not |
| silent | the copy shows no way to win, although there is one |

We count only positions that can be reached without a power cut and where a win still needs a command. "Too early" is mostly harmless: a reboot starts services that somebody had stopped. We report it apart from "loses", and "not known" too.

## Reading and replaying a table

`turning_point/play.py` prints a table as text and opens any position again. It does not trust the file: the verdicts are worked out again from the saved moves and grades. It ends with exit code 1 if the audit found a difference, repaired a lost position, or could not be run at all. `--at N` arms a fresh machine and gives it the shortest known commands, with a power cut only for positions that need one. After every step the state's fingerprint must be the expected one. `--then` runs a command in a whole copy, looks its new state up in the table and grades that copy anew. A table made by `check.py` can be read, but not opened again.

So a table made from hundreds of short-lived copies can be checked on a machine that lived through the whole path.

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

The kinds marked "exam only" are never practised, as [exam-plan.md](exam-plan.md) says. `wrong_config` is there to catch us out: its service reads the file again for every request, so memory never matters and whole copies must show no advantage.

The commands of an incident are the state-changing commands of its runbook with the problem's own values, wrong ones included, and stop, start, restart and reload of every service. Commands that only look are not in the list, because they lead back to the same position.

How far these incidents are from real ones is the subject of [real-incidents.md](real-incidents.md).

A family is accepted when, for 5 different seeds, the known-correct fix passes, doing nothing fails, and the rival action fails. The grader compares the end state with the problem's list, and reads what arrived outside from the partner's own journal, which the agent cannot change. Ways to cheat are part of the tests, and all must fail.

## The lesson

`teach.py` and `prepare.py`. This is one round of DAgger with an exact planner as the teacher. The student, Qwen3-4B, makes its own attempts at solved incidents. There is no second round with the trained student. Before each of its steps we read the machine's state and look its position up in the table. The table gives two next steps for the same conversation: the best command, and the best one according to files-only copies.

| Arm | What it learns from |
|---|---|
| `base` | nothing |
| `files` | the best command according to files-only copies |
| `whole` | the best command according to the table |

`files` and `whole` get exactly the same conversations, in the same number. Only the step to learn can differ. While the student cannot yet know which command is right, because it has not looked or has not seen a value the command needs, the lesson of both arms is the next look. Otherwise we would teach it to guess, and equal conversations could get contradicting lessons. Positions where either arm has nothing to teach are left out of both. We fine-tune one LoRA adapter per arm with equal settings. Only the action's own tokens count in the loss.

The exam is fixed in [exam-plan.md](exam-plan.md), and that file decides if this one differs. In short: 168 problems with seeds from 10,000 up, which practice never sees, of all seven kinds, three of which are never practised. Whole machines, the same problems for every arm. `whole` against `files` is the main comparison, with an exact paired test. We publish the result whichever way it goes. [follow-up.md](follow-up.md) lists what we added later and report apart.

## Parts

| Module | Job |
|---|---|
| `turning_point/engine` | Start a room, run a command, save a moment, open a copy, clean up. Virtax, Docker (no saving) and a toy for tests |
| `turning_point/problems`, `rooms/ops` | Make a problem from a family and a seed; cause it; read its state; grade it |
| `turning_point/solve.py`, `solve_job.py` | The solver, and a job that solves many incidents |
| `turning_point/play.py` | Read one table; open a position again |
| `turning_point/check.py` | Solve an incident that somebody else describes in a file, or a running machine of theirs |
| `turning_point/ask.py` | Ask a solved table a second question, without any machine |
| `turning_point/paper.py` | The rules of the room written a second time, on paper, to compare with solved tables |
| `turning_point/agent.py`, `model.py` | One command per turn, against a local open model |
| `turning_point/teach.py`, `prepare.py`, `dataset.py`, `train.py` | From tables and attempts to two adapters |
| `turning_point/exam.py`, `report.py`, `stats.py` | The exam and its comparison |

## Rules

- No output of a commercial model is used as training data. The student makes its own attempts, and the lessons come from the tables.
- A machine or model error is "no result", never "lost" and never "the agent failed".
- A machine is paused while the model thinks, so the world does not move on.
- A copy repeats random numbers that programs generate themselves (Virtax gives the kernel new ones). Attempts differ through the model's sampling.
- Everything runs on GitHub's free Linux machines, one laptop, and for the repeated training one PC with a graphics card. No paid GPU, no private key.

## Limits

One small model, one training run per arm in the exam, one kind of work, problems we wrote ourselves and chose because memory matters in them. A proof has the four conditions named above. We assume that a command does the same thing each time from the same state. For a pure code bug, saving files is enough.

## Prior work

- **Copy a live system, try every operation, skip known states, crash it and recover from the disk alone.** [FiSC](https://www.usenix.org/legacy/event/osdi04/tech/yang.html) (2004) did all of this with a whole kernel, on top of [CMC](https://www.usenix.org/legacy/events/osdi02/tech/musuvathi.html) (2002), to find bugs in file systems. Our loop and the power cut as a move are theirs. [MaceMC](https://www.usenix.org/conference/nsdi-07/life-death-and-critical-transition-finding-liveness-bugs-systems-code) (2007) looked for the critical transition, the step after which a system can no longer recover. On our small closed graphs we can compute it.
- **In this hackathon.** [Parly](https://github.com/tinotendamaisiri/parly) forks a live Virtax machine for every action and merges branches that reach the same state. [Placebo](https://github.com/nsatoshie-afk/placebo) and [vx-ramify](https://github.com/wellavelino/vx-ramify) try repairs in copies of a stuck machine and apply the one that works. [badluck](https://github.com/skillmerc/badluck) searches the futures of one point for rare failures. [Snapreacher](https://github.com/Lambersonistaken/snapreacher) restarts an agent from any step. [Interleave](https://github.com/justrach/hackerman) restarted agents from single steps and trained a small model on the results of whole attempts.
- **Working backwards** is how chess endgame tables are made.
- **Judging a step by restarting from it.** [VinePPO](https://arxiv.org/abs/2410.01679) and the pivotal token search of [Phi-4](https://arxiv.org/abs/2412.08905) do it with text, [BPO](https://arxiv.org/abs/2607.14171) and [SPROUT](https://arxiv.org/abs/2610.14405) with sandboxes. For coding tasks both restore files only. SPROUT makes that safe by forbidding background processes. [Agents' Last Doubt](https://arxiv.org/abs/2610.24194) runs every legal kind of action from a copied state and trains a controller on the outcomes.
- **Teaching a student on the states it visited.** This is [DAgger](https://arxiv.org/abs/1011.0686). [Revisiting DAgger](https://arxiv.org/abs/2605.12913) uses it for language agents, [CAST](https://arxiv.org/abs/2607.25308) asks exact game solvers about the visited states, and [LEAP](https://arxiv.org/abs/2410.05434) limits a teacher that sees more than the student.
- **Benchmarks for operators.** [PEB](https://arxiv.org/abs/2612.37838) has tasks where a restart wipes out the state that matters, and [SREGym](https://github.com/SREGym/SREGym/pull/1062) grades missing and duplicate deliveries. They evaluate agents. They do not compare kinds of copy.
- **Copying live environments.** [Crab](https://arxiv.org/abs/2604.28138), [TimeTravelContainer](https://arxiv.org/abs/2611.32255), [PicoVMs](https://arxiv.org/abs/2612.16603), [DeltaBox](https://arxiv.org/abs/2605.22781) and [StateFork](https://arxiv.org/abs/2609.38648). Crab and StateFork also measure what goes wrong when only files are restored: recovery after a crash, and the success of a search.

We have not found work that labels one live position by both kinds of copy, or that teaches two students from the two sets of labels. Our searches were not complete.
