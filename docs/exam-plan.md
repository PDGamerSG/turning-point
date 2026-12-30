# The exam, fixed before any trained model sat it

Written on 30 December 2026. At this time no adapter had been trained and no exam attempt had been made. The commit and the tag `exam-1` show when.

**Question.** Does it matter for a student whether its lessons come from whole copies of a live machine or from files-only copies?

**Arms.** `base`: Qwen3-4B (Q4_K_M), untrained. `files` and `whole`: the same model with one LoRA adapter each. Both adapters are trained on the same conversations, in the same number and order, with the same settings and seed. Only the command to learn can differ.

**Problems.** 168: seeds 10000 to 10023 of all seven kinds. Practice uses seeds below 10000 and only four kinds (`export_job`, `unsent_buffer`, `held_lock`, `wrong_config`). `poison_job`, `leader_lease` and `sign_off` never appear in practice. Kinds with a live and a dead version have twelve of each.

**Conditions.** One attempt per arm and problem on a freshly armed, whole machine. At most 8 steps, temperature 0.2, the same draw of the model's seed for every arm. All arms run the code of tag `exam-1`.

**Main comparison.** `whole` against `files`, share of problems passed, paired by problem, exact McNemar test, two-sided, 5%. One test, no correction needed.

**Also reported, whatever they show.**
- `whole` and `files` against `base`.
- Problems whose work is still alive, apart from the rest. We expect the difference there.
- The three kinds never practised, apart from the rest.
- `wrong_config`, where memory does not matter. We expect no difference there.
- How often each arm looked before it acted, whether its first move was right, and how often it did live work a second time.

**No result.** A sitting that fails because of the machinery is repeated once, and then counted as "no result" and reported. It is never counted as a fail. The report refuses to run if an arm sat only part of the exam.

**What this cannot show.** One model, one training run per arm, problems we wrote ourselves.
