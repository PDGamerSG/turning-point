# Follow-up questions

These are not part of the exam fixed in [exam-plan.md](exam-plan.md). They were added on 31 December 2026, before any exam result was known, and are reported apart from it.

## 1. Is telling as good as teaching?

If one sentence in the prompt gives the same result, nobody needs to train a model for this. So the untrained student sits the same 168 problems with the whole lesson in its instructions: work in progress lives in the memory of a service; if it is still alive, let it continue; if it is gone, start it again. The arm is called `base-told`. Nothing else differs from `base`.

**Answer** (31 December 2026, opened after the exam had its result): this instruction did not help. `base-told` passes **49 of 168**, `base` 52, the student taught by whole copies 152 ([run](https://github.com/PDGamerSG/turning-point/actions/runs/52837471304), [answers](../results/exam/base-told.jsonl)). It looked first in 117 of 120 problems, but gave a first move in only 32. That is one wording, and a student that rarely acts cannot show what it understood. Three more wordings, and the same one for the student of the disk copies, did not help either: [tell-more.md](tell-more.md).

## 2. What if services are stopped politely before the files are copied?

Our files-only copies are what a copy of the disk gives: flushed, but the services did not know. Some systems stop the services first. The solved tables already hold that case: follow `svc stop` for every service, then the power cut.

In `export_job` and `unsent_buffer` with the work alive, such a copy does **not** give the wrong advice "do it again". It shows the problem as solved, because the polite stop itself finished the work. So our finding is about plain disk copies. A polite stop avoids the wrong label here, but it does so by changing the machine it was meant to save.

## 3. Does the result repeat?

One training run per arm can only say that two adapters differ. After the exam both arms are trained twice more, with seeds 1 and 2: another start of the adapter and another order of the same lessons. Everything else stays the same, and the four new adapters sit the same 168 problems.

We will show all three gaps between `whole` and `files`. The first run, from the exam as planned, stays the headline whatever the others say. Three pairs are too few for a test of their own, so we only say whether they point the same way.

**Half answered.** Seed 1 was trained on 31 December 2026, after the exam, and its result is below. Seed 2 has not been trained, and we do not promise it before the hackathon closes.

**Before the first repeat.** Written on 31 December 2026, 12:43 Indian time. If seed 1 is trained today, it is on another machine: an NVIDIA RTX 5060 Ti in place of the Apple M1 Max. Both students of that pair are trained there, with the same lessons and settings, so the pair can be compared. It is not an exact repeat of the first run: the start of the adapter, the order of the lessons and the hardware differ.

**We expect:** `whole` again passes more than `files`, with a gap of at least 25 of 168, and again mostly in the practised kinds. We expect no clear difference in the new kinds. If the gap is below 10, or `files` is ahead, the first result was partly luck, and the first page will say so. Whatever comes out is published, and the first run stays the headline.

**The first repeat, seed 1: it repeats.** `whole` passes **144** of 168, `files` **91**, a gap of 53 after 50 the first time. Only `whole` passed 56, only `files` 3, exact McNemar, p < 0.001. [Run](https://github.com/PDGamerSG/turning-point/actions/runs/52949206954) of the frozen version `exam-1`, 336 sittings, none missing. [Every answer](../results/exam-seed-1), [both adapters and their training reports](https://github.com/PDGamerSG/turning-point/releases/tag/adapters-seed-1). The script that reads them was written before the answers were opened: `uv run python scripts/repeat.py`.

| Passed | `files`, first | `whole`, first | `files`, second | `whole`, second |
|---|---|---|---|---|
| all | 102 of 168 | **152** | 91 of 168 | **144** |
| practised kinds | 48 of 96 | 95 | 47 of 96 | 96 |
| kinds never practised | 54 of 72 | 57 | 44 of 72 | 48 |
| without `held_lock` | 102 of 144 | 129 | 91 of 144 | 120 |
| did live work again | 43 of 60 | 5 | 52 of 60 | 11 |

- **What we expected held:** a gap of at least 25, mostly in the practised kinds (49 of 53), and no clear difference in the new ones (only `whole` passed 7, only `files` 3, p = 0.34).
- **Both second students are weaker, and only in the new kinds.** `sign_off` fell from 13 to 8 of 24 for `whole` and from 7 to 3 for `files`, `leader_lease` from 20 to 16 and from 23 to 17. How a student does on a kind it never practised depends much on the training run.
- **The second `whole` is no better than the simple rule.** "Continue, and do it again only if the machine refuses" passes 144 too: 12 problems only the student passed, 12 only the rule.
- **Two pairs are not a proof.** They point the same way, with one small model, the same lessons and problems written by us.

Both students of this pair were trained with `--save-memory`, which computes some values again in place of storing them, because the graphics card was too small otherwise. It took 40 minutes for each.

## 4. What do rules without thinking score?

"Always do it again" and "always let it continue" are played on the same 168 problems, without a model. A trained student that scores no better than one of them has learned a habit, not a judgement. (Better is not proof of judgement either: [addendum](exam-addendum.md), section 2.)

**Answer** (31 December 2026, before any student's score was opened): "always continue" passes 108 of 168, "always do it again" 60. In `export_job`, `unsent_buffer`, `held_lock`, `leader_lease` and `sign_off` each rule is right in 12 of 24, because half of the work is alive. In `wrong_config` and `poison_job` the first rule stands for the one right command and passes all 48. Both rules are given the exact command, which a student has to find. [Run](https://github.com/PDGamerSG/turning-point/actions/runs/52844811431), [answers](../results/rules.jsonl).
