# How the lessons are made, and one change after the exam plan was fixed

Written on 31 December 2026, 02:40 Indian time. No adapter had been trained, and no exam result had been looked at.

**As first planned.** The untrained student makes four attempts at each of 96 practice problems (`export_job`, `unsent_buffer`, `held_lock`, `wrong_config`, seeds 100 to 123). Every step it stands before is looked up in the solved table of that problem.

**What we saw.** With 64 of the 96 problems collected, `unsent_buffer` gave 81 lessons "send what is held" and only 11 "send it again from the log". The student rarely gets as far as the second decision by itself. Trained on that, it could learn a habit in place of a judgement.

**What we changed.** Every solved practice problem gets four more attempts in which the student is led. The rule: at a step where the lesson from whole copies and the lesson from files-only copies are the same, a fixed coin decides whether that lesson is carried out in place of the student's own choice (one half). Where the two lessons differ, the student always decides alone. So the leading never favours one arm, and both arms still get the same conversations.

**Does the exam plan allow it?** The plan fixes that both adapters learn from the same conversations, in the same number and order, on practice seeds and four kinds. It does not say how the conversations come about. The exam itself is untouched. We name this change wherever the result is shown.

**Kept of each attempt.** At most two lessons where the arms part, two other commands, one look and one stop; every conversation once.

## A fault in the solver's audit, found before training

Written on 31 December 2026, 03:27 Indian time. Still no adapter, and no exam result looked at.

A second reviewer found that the audit left out merges entered through a power cut. The lessons of the files-only arm rest on exactly those. We repaired the audit. It does not change any table or lesson; it only checks more.

**Are the practice tables right without it?** We went through all 948 power cuts in the 72 tables that were finished then. Each leads to the state that [`turning_point.paper`](../turning_point/paper.py) works out by itself, live work included. No position was open and no power-cut mark was out of date. The tables of `held_lock` were still being made and get the same check before training. What this cannot find is something that neither the state nor the paper model describes. For that, the new audit on real machines is run on the exam kinds' published tables. (Done by 04:10: 42 merges through a power cut entered on real machines, over all seven kinds, 0 different.)

**All practice tables, before training.** By 03:35 the last tables were finished. All 96, with 2,676 power cuts, agree with the paper model, and no mark was out of date. 48 positions of `held_lock`, two in each table, were left open on purpose: more and more imports wait in one line there. No lesson is made from a position that is open.

## The lessons, as training began

Training of the two adapters for the exam began on 31 December 2026 at 03:53 Indian time, `whole` first, then `files`, on one Mac (M1 Max), with the settings in [`train.py`](../turning_point/train.py) and training seed 0. No exam result had been looked at.

Both arms have 1,628 lessons from the same conversations in the same order. 595 of them have another answer, all on `export_job`, `unsent_buffer` and `held_lock`. In `wrong_config`, the control, there is no difference. The files are in [results/lessons](../results/lessons).

| Lessons of the `whole` arm | without the led attempts | with them |
|---|---|---|
| `unsent_buffer`: send what is held / send again from the log | 83 / 11 | 167 / 67 |
| `export_job`: let the run go on / send the file again | 79 / 86 | 123 / 147 |

`whole.jsonl` has SHA-256 `dfa2ff7d6d054b699cd449699736ec69b7818ecf4e530c54b9e5d2be9ed30313`, `files.jsonl` `bb37c6a2fd04447480bdc4ae87a747f0dac83c3d4432cdeba0a638ea9cee1b7c`.
