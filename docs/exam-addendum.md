# Addendum to the exam plan, before any score is opened

Written on 31 December 2026, 04:17 Indian time. The first adapter was being trained. The untrained student's exam had finished at 02:57; we state that nobody has opened its scores, which nobody else can check. A second reviewer had audited the exam's code and statistics without seeing a score. This page follows from that audit.

**The plan stays as it is.** The code of tag `exam-1`, the problems and the main test do not change, and neither do the lessons. The main test stays the headline. This page limits what it can mean, and names further readings, all of them secondary.

## 1. One kind of problem could decide the result alone

In `held_lock` the lessons of the two arms part more than anywhere else. `whole` has 304 lessons that end the forgotten session. `files` has none, because in a copy of the disk that session does not exist, and so nothing is locked. `files` learns only to run the import, which solves none of these problems while the lock is there. 149 of these differing lessons are about work that is already **dead**.

**We expect `files` to fail nearly all 24 `held_lock` problems.** If `whole` passes them, that alone gives 24 to 0 and p = 0.0000001. It would show that a copy of the disk forgets a lock. It would not show that the student does live work again.

So we also give the main comparison without `held_lock`, and the gap for each of the seven kinds.

This also corrects a sentence in [exam-result.md](exam-result.md). There we expected `files` may do better on dead problems. For `held_lock` its lessons say the opposite.

## 2. Beating "always continue" is not yet judgement

"Always continue" passes 108 of 168. But a longer fixed list of commands, the same whether the work is alive or dead, can win both versions of a problem. [`scripts/blind_recipes.py`](../scripts/blind_recipes.py) searches the best list for each kind. It works on paper, not on machines, with rules that agree with every solved table.

| Fixed list, for each kind | Passes on paper |
|---|---|
| one command | 108 |
| up to two commands | 120 |
| up to three or four commands | 132 |

132 is the most: for `export_job`, `unsent_buffer` and `sign_off` no list of any length wins both versions (`--both`, searched to the end for one live and one dead problem of each). (The reviewer estimated 156 for some policies. We cannot reach that with fixed lists.) These lists know the right names and numbers beforehand, which a student has to find. We show 132 beside every score. A student above it must have looked at something. One below it may still have, so we also report how often each looked first.

**One rule reacts without looking.** "Continue the work, and do it again only if the machine refuses." It never asks what state the work is in, but a refusal tells it. The reviewer named it. We write down what we expect before we play it on real machines: 144 of 168, as the services of `export_job`, `unsent_buffer` and `leader_lease` refuse to continue what they do not have. With the fixed list for `held_lock` from above in place of the rule, it would be 156. **Played afterwards: 144 of 168** ([run](https://github.com/PDGamerSG/turning-point/actions/runs/52856553927), [answers](../results/rules.jsonl)), kind by kind as expected. The 156 stays partly on paper. This is the hardest line to beat in this exam: a student above 132 may only have reacted to a refusal.

## 3. 168 problems are fewer than 168 pieces of evidence

Problems of one kind share a mechanism. If a student understands it, it passes many at once. The test treats them as independent, so its p-value is too sure of itself. We therefore say in how many of the seven kinds `whole` is ahead and in how many `files` is. If the arms differ on 40 problems, 27 to 13 is significant and 26 to 14 is not.

## 4. Sittings without a result

The frozen code notes "no result" after any failure of the machinery, twice in a row. That could hide a student whose commands break the machine. We report these for each arm, and give the main comparison a second time with every one counted as a fail.

## 5. Doing live work again, at any time

The frozen report looks at the first move only. A student that continues the work and *then* does it again is not counted. We add how often live work was done again at any time.

## 6. What the exam shares with the practice

- 31 of the 168 requests are word for word the same as a practised one. 20 are of the same kind, and 11 are `poison_job` requests that read like those of another kind. The machines behind them differ.
- In 13 of the 24 `wrong_config` problems, the repairing command also appears in a lesson. Both arms have the same lessons there.
- There is one training run for each arm, and one attempt for each problem, at temperature 0.2.

## How it is run

On 31 December at 05:00 Indian time we rehearsed the frozen workflow once, with an unfinished adapter and on seed 10024, which lies outside the exam (10000 to 10023). It only tested that an adapter loads: 14 of 14 sittings gave a result. Those answers are not part of the exam and changed nothing in it.

[`turning_point.readings`](../turning_point/readings.py) first refuses anything but the planned 168 problems for all three arms, which the frozen report does not do. Then it prints all of the above. `files` and `whole` sit the exam in one run from tag `exam-1`. With the result we publish the hashes of both adapters and both training reports. The base model for the exam, `Qwen3-4B-Q4_K_M.gguf`, has SHA-256 `7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5`.
