# Does the lesson reach a kind of problem that nobody practised?

A follow-up, not part of the exam fixed in [exam-plan.md](exam-plan.md). Written on 31 December 2026, 12:32 Indian time. The result of the [exam](evidence.md#the-exam) was known. No student described here had been trained.

## The question

In the exam the student taught by whole copies (`whole`) was far ahead of the student taught by files-only copies (`files`) on the kinds both had practised. On the kinds never practised we found no clear difference. Those kinds are few. In one of them, `poison_job`, even the untrained student passes everything. Another, `sign_off`, needs two right commands in a row, which no lesson showed.

So we ask it the other way round. We take a kind that did separate the two students, leave its lessons out, and train both again. Did they learn "ask whether the work is alive", or only what to type for each tool?

## Why these two kinds

`unsent_buffer` first, then `export_job`. In the exam both had the same clean gap: `whole` passed 24 of 24, `files` 12 of 24. `files` did the live work again in 12 of 12 live problems. We chose them for that gap, after seeing it. The third kind with a large gap, `held_lock`, is about a forgotten lock that a copy of the disk does not have. It says less about doing work again.

## What is trained

Each experiment trains two new students from the same untrained model. They get the [published lessons](../results/lessons) without the lines of one kind. Nothing is added, and the order stays the same.

| | without `unsent_buffer` | without `export_job` |
|---|---|---|
| Lessons for each student, of 1,628 | 1,237 | 1,173 |
| of them with another answer for `whole` than for `files` | 428 | 471 |
| Updates, of 814 | 620 | 588 |

Both students of a pair have the same conversations in the same order. The settings in [`train.py`](../turning_point/train.py) and the training seed, 0, are those of the first run. Fewer lessons also mean fewer updates and another shuffled order. So a new student differs from the first one by more than the missing kind. The two students of a pair differ only in their answers.

Then both sit the same 168 problems as in the exam, all seven kinds, with the code of tag `exam-1`. The untrained student does not sit again.

SHA-256 of the shorter files:

| File | without `unsent_buffer` | without `export_job` |
|---|---|---|
| `whole.jsonl` | `53afd0eff154fb679b16288248be1c1cec0d54a3c7447d04eb2fdfe2a9b41e3a` | `0e1209a20c1bcca18378b405c7939c0df6fafde0f16d429a2a1d663c5e5ffb2f` |
| `files.jsonl` | `e83402e1c0d6496c4a264c361d438816659653eec4c74cc7286697b40971b717` | `d0a0aaab0e03aa33b6a7f0575627994fea109fa07d9aa6b49ecc4dbe028e9355` |

## What we expect

In the kind left out, `whole` does live work again less often than `files`. But it passes far fewer than the 24 of 24 of the first run, because nobody showed it the commands of that tool.

If both do live work again equally often, the lesson stays with its tool. Then the students learned habits for each tool and not a principle, and we will say so.

## How it is read

**One count for each experiment:** in how many of the 12 live problems of the kind left out was the live work done again, at any time, by `whole` and by `files`.

- **It is no new headline.** The exam stays the main result, whatever comes out here.
- **There is no test.** Twelve problems of one kind share one mechanism. We show the counts and call a difference a sign, not a proof.
- **Doing nothing is not judgement.** A student that never acts does not do work again either. So we also show how often each continued the work first, and how often it did neither.
- Beside it stand the passes for all seven kinds, live and dead apart, next to the students of the first run. A sitting without a result is shown as such.
- Both experiments are reported if both are run. If only one is run, or none, we say that.

**What it cannot show.** Whether the lesson reaches problems outside our own seven kinds. The kind left out still shares its machine and its way of asking with the others. `held_lock` and the other of the two kinds stay in the lessons, and they too teach the difference between alive and gone. It is one training run for each student.
