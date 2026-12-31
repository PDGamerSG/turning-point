# Telling the lesson in other words

Written on 31 December 2026, 12:10 Indian time. Added **after** the exam had its result, and before any of these attempts was run. Not part of the exam.

After the exam we opened a run from the night before: the untrained student with the whole lesson in its instructions passed 49 of 168, without it 52. That was one wording. And it says less than it seems: the untrained student gave a first move in only 46 of 120 problems, and in 32 when it was told the lesson. A student that does not act cannot show whether it understood.

So the same 168 problems are sat four more times. All else is as in the exam.

| Arm | Student | What it is told |
|---|---|---|
| `base-told-steps` | untrained | what to do, step by step, and that it must act |
| `base-told-twice` | untrained | why a second start is the worst mistake, and that it must act |
| `base-told-example` | untrained | the lesson and two short worked examples, one alive and one gone. They are of the kind `export_job`, so that kind is easier for it |
| `files-told` | taught by copies of the disk | the first wording. This student knows the tools and acts, but learned to do the work again |

The words are in [`agent.py`](../turning_point/agent.py) (`RULES`).

**We expect:** `steps` and `twice` pass fewer than 80. `example` passes most of the three, but fewer than the student taught by whole copies (152). `files-told` passes more than the 102 without the sentence, and fewer than 152. If one of them reaches 152, one sentence does as much as our training, and we say so on the first page.

**How we read it.** The number passed for each arm, by kind and for live and dead work. One comparison: the student taught by whole copies against the best of these four, exact McNemar, two-sided. To pick the best afterwards is unfair to our own result, and that is the right direction.

## The result

[Run](https://github.com/PDGamerSG/turning-point/actions/runs/52917724021), 31 December 2026, 672 sittings, none missing. The script that reads them was written before anybody had seen an answer: `uv run python scripts/told.py`. [Every answer](../results/exam).

| Student | Told | Passed of 168 | Gave a first move, of 120 | Did live work again, of 60 |
|---|---|---|---|---|
| untrained | nothing | 52 | 46 | 12 |
| untrained | the lesson, first wording | 49 | 32 | 10 |
| untrained | step by step (`steps`) | 46 | 51 | 15 |
| untrained | why twice is the worst (`twice`) | 53 | 58 | 18 |
| untrained | with two worked examples (`example`) | 58 | 84 | **28** |
| taught by copies of the disk | nothing | 102 | 120 | **43** |
| taught by copies of the disk | the lesson, first wording (`files-told`) | **104** | 120 | **44** |
| taught by whole copies | nothing | **152** | 120 | **5** |

**In none of five wordings did telling do what the training did.** Against the best of the four new ones, `files-told`, only `whole` passed 53 problems and only `files-told` 5, exact McNemar, p < 0.001. All of our expectations held.

- **The student of the disk copies did not follow the sentence.** "If it is still alive, never start it a second time" stood in its instructions, and it started live work a second time as often as before, 44 against 43 of 60.
- **The worked examples made the untrained student act, not judge.** It gave a first move in 84 of 120 problems in place of 46, and then did live work again more often, 28 against 12. It gained in `export_job`, the kind of the examples (17 against 9 of 24), and nowhere clearly.

**What it does not show.** One small model of 4 billion parameters. A larger one may well follow such a sentence. And a student trained without instructions of this kind may have learned to pass over them.
