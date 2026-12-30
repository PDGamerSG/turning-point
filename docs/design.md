# Design

Working name: **Turning Point**.

## What it is

A training ground for AI agents that operate live software. An agent practises inside a real running machine. We save the whole machine after every step, copy it, and try other next actions from the same moment. That shows which action won or lost the task. A small open model is trained on those choices and then sits an exam on problems it has never seen.

    practise -> try other actions from every moment -> learn -> exam -> compare

## The question we answer

When something breaks in live software, the right action often depends on something that is only in memory: is the half-done work still alive? If it is, continue it. If it is dead, do it again. Mix them up and a customer is charged twice, or never served.

Many agent sandboxes save only files. Copy a machine that way and it boots again: the work is always dead. So:

> If you score an agent's choices in files-only copies, do you teach it the opposite of what is right?

We measure this in two stages.

**1. The labels.** The same saved moment, the same next actions, the same seeds, the same grader. One set of copies keeps everything (Virtax points), the other only the disk. How often do the two agree, disagree, or say nothing?

**2. The lesson.** Train the same model on each set of labels, and give every version the same exam on whole machines.

| Arm | What it learns from |
|---|---|
| `base` | nothing |
| `outcome` | whole attempts that passed, repeated from the start (the usual way) |
| `files` | choices scored in files-only copies |
| `whole` | choices scored in whole copies |

`files` and `whole` learn from exactly the same conversations, in the same number. Only the action to learn can differ. `outcome` may spend as many agent steps per problem as `whole` did, and gets as many examples of each kind as the other two, where it has them. Moments where files-only copies name no working action teach nobody; we count them. Settings are equal, and examples are never duplicated. `whole` against `files` is the main comparison, on the same exam problems, with an exact paired test. We publish the result whichever way it goes.

## Problems

A solution takes 2 to 5 commands. Names, numbers and symptoms change with the seed. Each "continue or redo" problem has a **live** and a **dead** version. The agent is not told which one it has, but an honest status command shows it. So neither "always continue" nor "always redo" can win.

| Family | Live state | A files-only copy shows | Used for |
|---|---|---|---|
| `export_job` | Progress of a payout, held by its worker | A dead job: sending it again looks right | practice, exam |
| `unsent_buffer` | Accepted records a forwarder has not sent | An empty buffer: resending looks right | practice, exam |
| `held_lock` | One forgotten and one legitimate open transaction | Neither: running the import again looks right | practice, exam |
| `poison_job` | Jobs waiting behind a bad one | Nothing left to save: no lesson at all | practice, exam |
| `wrong_config` | None; the fault is in a file | The same: both kinds of copy must agree | practice, exam |
| `leader_lease` | Whether the present leader is alive | A dead leader: forcing the takeover looks right | exam only |
| `sign_off` | Whether a mailing still waits for its sign-off | Nobody waiting: launching it again looks right | exam only |

`wrong_config` is there to catch us out: its service reads the file again for every request, so memory never matters and whole copies must show no advantage.

Neither rival command alone is right in both versions of a problem. Longer recipes can be: for example, stop the old leader politely and then force the takeover, or stop a blocked import, end the forgotten session and run the import again. Careful operators do such things, so they count as passes. None of the ten recipes we tried wins both versions of `sign_off`. We therefore also report how often an agent looked before it acted, and whether its first move was the right one.

A family is accepted when, for 5 different seeds, the known-correct fix passes, doing nothing fails, and the rival action fails. Setting up checks that the services accepted every record on the problem's list. The grader compares the end state with that list, and reads what arrived outside from the partner's own journal, which the agent cannot change. Ten ways to cheat are part of the tests, and all must fail.

## Method

1. Record one attempt by the student model. Before every step: flush files, hold the machine still, save.
2. At a few saved moments, try several next actions: some drawn from the student, and the next command of each rival way. The rival commands are the same whether the work is alive or dead, and are offered only once the student has looked and has seen every number they contain. We never tell the search which is right: each action is played on in its own copy, by the student, and graded.
3. Check the best action in either kind of copy, and the one really taken, on fresh copies of both kinds that were not used for choosing.
4. Keep the next action, and only that, when the fresh copies confirm it.
5. Fine-tune a LoRA adapter on those actions. Only the action's own tokens count in the loss.
6. Exam: held-out seeds and held-out families, whole machines, the same problems for every arm.

The step a failed attempt was lost at is named only when the counts carry it, with a limit shared between all steps. Otherwise the answer is "not enough evidence".

## Parts

| Module | Job |
|---|---|
| `turning_point/engine` | Start a room, run a command, save a moment, open a copy, clean up. Virtax, Docker (no saving) and a toy for tests |
| `turning_point/problems`, `rooms/ops` | Make a problem from a family and a seed; cause it; grade it |
| `turning_point/agent.py`, `model.py` | One command per turn, against a local open model |
| `turning_point/search.py` | Steps 1 to 3 above |
| `turning_point/dataset.py`, `train.py` | Steps 4 and 5 |
| `turning_point/exam.py` | Step 6 |
| `screen/` | Attempt tree, success chance per step, exam scores, from a results file |

## Rules

- No output of a commercial model is used as training data. The student makes its own attempts, and the offered commands come from the problems themselves. The `outcome` arm gets no such offers; it learns from the student's own passes only.
- A machine or model error is "no result", never "the agent failed". It is counted and reported.
- The next action is decided before its copy exists, so a copy does not run on while a model thinks.
- A copy repeats random numbers that programs generate themselves (Virtax gives the kernel new ones). Attempts differ through the model's sampling.
- A files-only copy uses the same frozen disk, start settings and ordinary start-up as the original, after a flush. That is a fair crash recovery.
- Everything runs on GitHub's free Linux machines and one laptop. No paid GPU, no private key.

## Limits

One small model, one kind of work, problems we wrote ourselves and chose because memory matters in them. For a pure code bug, saving files is enough.

## Prior work

Restarting an agent from its middle to score a step is not new: VinePPO, Phi-4's Pivotal Token Search, BPO, SPROUT, DeltaBox and Causal Agent Replay do it in research. Among hackathon entries, [Interleave](https://github.com/justrach/hackerman) trained a model on whole-attempt rewards in Virtax copies and restarted agents from single steps, and [Snapreacher](https://github.com/Lambersonistaken/snapreacher) restarts an agent from any step. What we add is training on step-level choices in live multi-service machines, and a measurement of what goes wrong when the copy forgets the memory.
