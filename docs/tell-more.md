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
