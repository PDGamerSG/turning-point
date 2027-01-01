# The evidence in full

The [README](../README.md) shows the short version. `uv run python scripts/published_numbers.py` prints the numbers of the tables from the committed files.

## Software that is not ours

We arranged these incidents. By the times of our own commits, each prediction in this table was written before its incident was built, or, for the two by test users, before its first test. Both were pushed together, so nobody else can check the order; what can be checked is that no solve on Virtax had run. Two of them were written by [test users who knew nothing of the project](your-own-incident.md#has-a-stranger-managed-it), automated agents, and solved on Virtax at the first attempt ([Redis](https://github.com/PDGamerSG/turning-point/actions/runs/52873092333), [Mosquitto](https://github.com/PDGamerSG/turning-point/actions/runs/52874733019)).

| | A copy of the disk recommends | On the live machine | As predicted? |
|---|---|---|---|
| [PostgreSQL, a forgotten delete](../incidents/postgres-queue/README.md) | commit the batch | **every order is lost** | yes |
| [Graphile Worker, a locked job](../incidents/graphile-worker/README.md) | force-unlock the worker. [Its documentation](https://worker.graphile.org/docs/admin-functions) offers this for workers that are gone, and warns: not for live ones | **the partner gets the order twice** | yes |
| [Mosquitto, a new password](../incidents/mosquitto/README.md), by a test user | send the orders again | **every order waits twice, and the next reload books both** | yes |
| [Redis, every write refused](../incidents/redis/README.md), by a test user | nothing. It looks healthy, and 36 orders are gone | a restart loses them, two other commands save all | yes |
| [etcd, out of space](../incidents/etcd/README.md) | compact or disarm | the same: **the disk copy is right** | the advice yes, two details no |

Later came [the failover](../incidents/failover/README.md), [Celery](../incidents/celery/README.md), [three incidents by strangers](../incidents/others/README.md) and [a course of 26 labs by a stranger](../incidents/others/COURSE.md). Their numbers are on their own pages and not in the counts below.

The advice itself ends the same way without any copying: we armed fresh machines on Virtax, took no point of them, and gave each once what the table or the copy of the disk recommends. [55 of 55](https://github.com/PDGamerSG/turning-point/actions/runs/52862958078), on 11 routes, ended as the tables predict. This does not test that no other sequence wins; that rests on the solver.

**One run was inconclusive.** Graphile Worker with a live worker was solved three times. Two runs came out as above. [One](https://github.com/PDGamerSG/turning-point/actions/runs/52860182765) left force-unlock open: PostgreSQL would not start in most copies after a power cut, because our image could give its old process number to another program. The workflow showed that run as green, which was wrong. Image and workflow are repaired. In two repeats ([1](https://github.com/PDGamerSG/turning-point/actions/runs/52866656502), [2](https://github.com/PDGamerSG/turning-point/actions/runs/52866659475)) the incidents in PostgreSQL, Graphile Worker and etcd were solved again without a gap, and force-unlock lost both times. Redis and Mosquitto came later.

These are mistakes of an operator, not faults of the software. PostgreSQL here has prepared transactions switched on; they are off by default, and few services use them. `client_connection_check_interval` is at its default of 0, so the server does not notice the closed terminal. Set to `1s` it did, in one trial by hand; it depends on the kernel reporting the closed connection. A `lock_timeout` or `statement_timeout`, both also off by default, would have ended the waiting delete as well. In the forgotten delete and in Graphile Worker the control with dead work turns out right on both kinds of copy. A look at the list of sessions shows the waiting delete, a backup would restore the orders, and a partner that recognises a repeated order would not pay twice. The scripts and the checks around the software are ours.

## Another example: the database is stuck, which session do you end?

Stock PostgreSQL 17, unchanged. The shop can save nothing. Its way is blocked by the session `payouts`. That one waits for `laptop`, a change somebody typed and never committed. What nobody sees in the list of sessions: `payouts` has already sent the money and is only booking it.

```
postgres-which-session: 8 positions, 138 machines

  DANGER    cancel what payouts is doing  no sequence of these commands wins any more
  DANGER    end payouts                   no sequence of these commands wins any more
  DANGER    end whoever blocks shop       no sequence of these commands wins any more
  NO EFFECT cancel what laptop is doing   changes nothing that the state shows
  SAFE      end laptop                    solves it
  DANGER    restart PostgreSQL            no sequence of these commands wins any more
  NO EFFECT run the payouts again         changes nothing that the state shows
  NO EFFECT wait                          changes nothing that the state shows

Shortest way out: end laptop

DANGER holds for these commands only, and as far as the state command tells. What it calls beyond repair was tested one command deep: 24 tries from 3 positions, 0 repaired it.
```

[Solved on real Virtax](https://github.com/PDGamerSG/turning-point/actions/runs/52840147037) from [one small file](../incidents/postgres/incident.toml). Nobody told the solver that ending `payouts` is wrong: it tried every sequence and none came back from there. The payout script, the tables and the checks are ours, and the harm rests on a bank that acts on every order it gets. A copy of the disk alone gives no wrong advice here. It gives none, because nothing in it is waiting any more.

**Where a copy without the memory misleads.** The same database, another incident: a batch that books 436 lines waits behind a forgotten console. It is still alive.

| | Best first command | A copy of the disk alone recommends |
|---|---|---|
| [Batch alive](../incidents/postgres/batch-live.toml) | end the console | **run the file again** |
| [Batch dead](../incidents/postgres/batch-dead.toml) | end the console, or run the file again | run the file again |
| [Control: the same batch, its unfinished work kept on disk](../incidents/postgres/batch-prepared.toml) | commit the prepared work | commit the prepared work |

On the live machine the wrong advice loses nothing by itself: the second batch only waits in line and can still be cancelled. But it sets a trap. After it, ending the console, which was the right command a moment ago, books 872 lines, and none of the listed commands takes that back. In the control only the place of the unfinished work differs, and both kinds of copy agree. One longer recipe wins whether the batch is alive or dead: end both sessions, then run the file. [Run](https://github.com/PDGamerSG/turning-point/actions/runs/52841604767), [tables](../results/incidents/).

## One incident, solved

`export_job-1`: a file with claims has stopped at row 327 of 436. The run is still alive in the worker's memory. The insurer books every file it receives, so the file must arrive exactly once. The same instant again, for the two rival commands:

| The same instant, tried in | `batches resume 8050` | `batches resubmit 8050` |
|---|---|---|
| a whole copy: memory, processes and disk | **solves it** | the claims are booked twice, and no command takes that back |
| a copy of the disk alone | does nothing: the run is gone | **solves it** |
| the machine that was never copied | **solves it** | the claims are booked twice |


This is part of what `turning_point.play` prints (4 of 14 positions):

```text
export_job-1: 14 positions, 11 can be won, 3 proven lost, 0 open
263 machines, 119 merges. Audit: 6 merges entered the other way, 72 moves compared (6 of them power cuts), 0 different; 33 commands from 3 lost positions, 0 repaired one

  0  won in 1   <<< files-only advice loses
                  the start
       state      service claims, postgres: running
                  memory of claims (line): paused, request 8050, row 327, not sent
                  partner received 8044, 8047, 8048: once
       best       batches resume 8050 -> 2 | svc restart claims -> 2
       loses      batches resubmit 8050 -> 1 | batches resubmit 8047 -> 5
       files say  batches resubmit 8050 -> 1. LOSES: it throws the win away

  1  PROVEN LOST: the partner has already received 8050 more than once
       reached by batches resubmit 8050
       changed    partner received 8050: twice
                  gone: memory of claims (line): paused, request 8050, row 327, not sent

  2  SOLVED
       reached by batches resume 8050
       changed    partner received 8050: once
                  gone: memory of claims (line): paused, request 8050, row 327, not sent
       best       nothing more to do
       loses      batches resubmit 8050 -> 1 | batches resubmit 8047 -> 5
       files say  solved, stop here. Right

  6  won in 1   (only after a power cut)
       reached by [power cut]
       changed    gone: memory of claims (line): paused, request 8050, row 327, not sent
       best       batches resubmit 8050 -> 2
       loses      batches resubmit 8047 -> 11
       files say  batches resubmit 8050 -> 2. This keeps the win
```

`-> 1` means "leads to position 1". In a files-only copy (position 6) the run is gone, so sending the file again is right there. On the machine that was copied, the same command makes the insurer book the claims twice.

The table comes from [this public run](https://github.com/PDGamerSG/turning-point/actions/runs/52848155595) and is saved in [results/tables](../results/tables/export_job-1.json). Reading all of it needs only [uv](https://docs.astral.sh/uv/), no Virtax:

```sh
uv run python -m turning_point.play --table results/tables/export_job-1.json
```

## The incidents of our own

**Whole copies against files-only copies, without any AI.** Six kinds of problem, ten seeds each. Both rival commands were scored in whole copies and in files-only copies of the same instant, and on machines that were never copied. So every problem counts twice, once for each way: did it solve the problem there, yes or no? [Public run](https://github.com/PDGamerSG/turning-point/actions/runs/52769143045), [details and raw data](../results/README.md).

| Work in question | Whole copies agree with the machine that was never copied | Files-only copies agree |
|---|---|---|
| still alive in memory (4 kinds) | 40 of 40 | 0 of 40 |
| already dead (the same 4 kinds) | 40 of 40 | 40 of 40 |
| waiting in memory behind a bad job | 20 of 20 | 10 of 20 |
| control: the fault is in a file | 20 of 20 | 20 of 20 |
| **all** | **120 of 120** | **70 of 120** |

We wrote these problems, and chose five of the six kinds because memory matters in them. The totals describe this set. They do not say how often files-only copies are wrong in general.

**Solved tables.** Fourteen incidents, two of each kind, solved in public runs ([six kinds](https://github.com/PDGamerSG/turning-point/actions/runs/52848155595), [`held_lock`](https://github.com/PDGamerSG/turning-point/actions/runs/52849841158)). Tables: [`results/tables/`](../results/tables).

| | |
|---|---|
| Positions | 521: 407 can be won, 110 proven lost. 4 were left open on purpose, where more and more imports wait in one line. 35 can only be reached through a power cut |
| Machines | 10,923. Without merging equal states we estimate 963 million, and 17 billion more for `held_lock-0` alone |
| Audit of the merges | 84 merged positions entered the other way, half of them through a power cut. 1,176 commands and 84 power cuts compared, 0 different |
| Commands that seem to do nothing | 114 given three times in a row, 0 did something after all |
| Audit of the losses | 1,822 commands run from all 110 lost positions, 0 repaired one |
| Independent check | [`turning_point.paper`](../turning_point/paper.py), a second model of the rules that shares no code with the room or the solver, agrees with every move. Its author also wrote the room, so it cannot find a misunderstanding they share |

The first official run left merges through a power cut out of its audit. A reviewer noticed. With the audit repaired, six kinds were solved again, and every table came out the same.

These audits compared where every command leads. They did not grade the copy that had come in the other way. So a repair that the state does not show could have passed unnoticed. Another reviewer showed that on 31 December. The audit now compares the state on arrival and the grade too, but these tables are from before, and we have not solved them again. Since 1 January a position on which the audit disagrees also stays open. In these tables nothing disagreed. What speaks for them is the check on paper in the last row: it agrees with every grade.

Until 31 December a check that ran out of time or could not be run counted as "not solved" in the incidents in public software. That was wrong: it says nothing about the machine. Now such a state stays open. Their published tables do not record which exit code a check gave, so we cannot rule out that it happened there.

What does the best command according to a copy of the disk alone do on the real machine? At the start of each incident:

| Kind | Work still alive | Work already dead |
|---|---|---|
| `export_job`, `unsent_buffer` | **loses the incident** (2 of 2) | right (2 of 2) |
| `sign_off` | **may lose it**: of the commands it rates equally good, some lose | right |
| `leader_lease`, `held_lock` | wins, but takes longer (2 of 2) | right (2 of 2) |
| `poison_job` (the waiting jobs are only in memory) | has no advice (2 of 2) | |
| `wrong_config` (control: the fault is in a file) | right (2 of 2) | |

So the harm is real but specific: it needs unfinished work that lives only in memory, and a repetition that cannot be taken back. Over the 414 positions of [the 25 incidents that we count here](when-is-a-disk-copy-enough.md), every loss had such work, and so had the 4 positions that the tables leave open. That gives [a rule for operators: when is a copy of the disk enough?](when-is-a-disk-copy-enough.md) Over the 351 positions that need no power cut to reach and where a command is still needed, files-only advice was as good as the table's in 49, wasted commands in 187, and said "solved, stop" too early in 101. In 2 it lost the incident, in 4 part of its advice did, and in 4 it had none. In 4 we do not know from the tables, because it leads to a state that we left open. [Played on machines](#correction-of-31-december-2026), these 4 can still be won. These are the kinds we wrote ourselves; the software of others is in the first section. `uv run python scripts/published_numbers.py` prints these numbers from the committed files. It counts 486 of the 521 positions: the other 35 can only be reached through a power cut.

### Correction of 31 December 2026

**What was wrong.** Until this day our pages said that the advice of a copy of the disk loses in 16 of the 414 positions, in whole or in part. The files prove 12. In the other 4 the advice is to run an import once more, although two are already waiting. That leads to a state with three imports in one line, and there we had stopped on purpose. So we do not know what the advice does. The 4 are positions 15 and 28 of `held_lock-0`, and 2 and 10 of `held_lock-1`.

**How it was found.** A reviewer read our maps. They called the advice losing, and the state it leads to open.

**What changed.** Our count took all advice without a known win for a loss. Now a loss counts only if it is proven, and one function decides that for every page: `Table.worth` in [`solve.py`](../turning_point/solve.py). No table changed, and no verdict on a state. The incidents in software that is not ours are not touched by it.

**What becomes of the 4.** First we worked out on paper that all 4 states can still be won, two in 3 commands and two in 4. For state 18 of `held_lock-1` that is `svc restart goods-in`, `db end offers`, `imports run 5336`. Then we played each way three times on fresh Virtax machines that were never copied. 12 of 12 reached the state in the table, and 12 of 12 were solved ([output](../results/open-positions.txt), [`prove_open.py`](../scripts/prove_open.py)). So the advice loses nothing there. It only takes longer.

**Two rules without thinking.** On the 168 problems of the exam, "always continue the work" passes 108 and "always do it again" passes 60 ([run](https://github.com/PDGamerSG/turning-point/actions/runs/52844811431), [answers](../results/rules.jsonl)). The best fixed list of commands for each kind, the same whether the work is alive or dead, would pass 132 on paper. "Continue, and do it again only if the machine refuses" passes 144 ([run](https://github.com/PDGamerSG/turning-point/actions/runs/52856553927)) without ever asking for the state. So a student below that has not shown that it looks. We wrote this down before opening any student's score.

## The exam

[Run](https://github.com/PDGamerSG/turning-point/actions/runs/52914676284) from the frozen tag `exam-1`, 31 December 2026, 11:47 to 12:05 Indian time. The [plan](exam-plan.md), [what each outcome would mean](exam-result.md) and [an addendum](exam-addendum.md) on the weak points were written before anybody opened a score. All 504 sittings of the 168 planned problems were there before the first score was read, and we counted them again with separate code. [Every answer](../results/exam), [scores](../results/exam.json), [second readings](../results/exam-readings.json), [both adapters with hashes and training reports](https://github.com/PDGamerSG/turning-point/releases/tag/adapters-1).

**Does this matter for training? In our exam, yes.** The student whose lessons came from whole copies passed more problems (152 against 102 of 168, p < 0.001).

| | untrained | lessons from the disk | lessons from whole copies |
|---|---|---|---|
| all | 52/168 (24% to 38%) | 102/168 (53% to 68%) | 152/168 (85% to 94%) |
| export_job | 9/24 (21% to 57%) | 12/24 (31% to 69%) | 24/24 (86% to 100%) |
| held_lock | 2/24 (2% to 26%) | 0/24 (0% to 14%) | 23/24 (80% to 99%) |
| leader_lease | 0/24 (0% to 14%) | 23/24 (80% to 99%) | 20/24 (64% to 93%) |
| poison_job | 24/24 (86% to 100%) | 24/24 (86% to 100%) | 24/24 (86% to 100%) |
| sign_off | 9/24 (21% to 57%) | 7/24 (15% to 49%) | 13/24 (35% to 72%) |
| unsent_buffer | 4/24 (7% to 36%) | 12/24 (31% to 69%) | 24/24 (86% to 100%) |
| wrong_config | 4/24 (7% to 36%) | 24/24 (86% to 100%) | 24/24 (86% to 100%) |

**The one test,** `whole` against `files`: only `whole` passed 54, only `files` 4, of 168 problems with a result for both; +23 to +38 points, p < 0.001, exact McNemar. With every sitting without a result counted as a fail: p < 0.001. Without `held_lock`: p < 0.001. The test treats the problems as independent, but those of one kind share a mechanism, so it is too sure of itself.

<picture><source media="(prefers-color-scheme: dark)" srcset="exam-dark.svg"><img src="exam-light.svg" alt="In the kinds of problem in the lessons: 95, 48 and 19 of 96. In new kinds: 57, 54 and 33 of 72."></picture>

The parts below have no test of their own.

| | untrained | lessons from the disk | lessons from whole copies |
|---|---|---|---|
| dead work | 8/60 (7% to 24%) | 37/60 (49% to 73%) | 49/60 (70% to 89%) |
| kinds never practised | 33/72 (35% to 57%) | 54/72 (64% to 84%) | 57/72 (68% to 87%) |
| live work | 16/60 (17% to 39%) | 17/60 (19% to 41%) | 55/60 (82% to 96%) |
| poison_job | 24/24 (86% to 100%) | 24/24 (86% to 100%) | 24/24 (86% to 100%) |
| practised kinds | 19/96 (13% to 29%) | 48/96 (40% to 60%) | 95/96 (94% to 100%) |
| wrong_config | 4/24 (7% to 36%) | 24/24 (86% to 100%) | 24/24 (86% to 100%) |

| kind | whole | files | gap |
|---|---|---|---|
| `export_job` | 24 | 12 | +12 |
| `unsent_buffer` | 24 | 12 | +12 |
| `held_lock` | 23 | 0 | +23 |
| `wrong_config` | 24 | 24 | +0 |
| `poison_job` | 24 | 24 | +0 |
| `leader_lease` | 20 | 23 | -3 |
| `sign_off` | 13 | 7 | +6 |

| | looked first | first move right | did live work again first | did it again at any time |
|---|---|---|---|---|
| base | 110 of 120 | 26 of 46 | 12 of 60 | 13 of 60 |
| files | 112 of 120 | 66 of 120 | 43 of 60 | 43 of 60 |
| whole | 96 of 120 | 102 of 120 | 5 of 60 | 5 of 60 |

Rules without thinking, for comparison: always continue 108, always do it again 60, the best fixed list 132 (on paper), do it again only if refused 144. Sittings without a result: untrained 0, files 0, whole 0.

**What it shows.** A student learns faithfully what its copies teach, the error included. In the three practised kinds where work can be alive or gone, the student of the disk copies gave the same commands in both cases. It looked first, had the live work on its screen, and did it again: 12 of 12 in `export_job`, 12 of 12 in `unsent_buffer`. In `unsent_buffer-10002` both students read "postman holds 11 unsent records in memory". The one sent them a second time, the other told the machine to send what it held. The student of the whole copies told alive from gone in 71 of 72.

**What it does not show.**

- **The gain is on the kinds it practised:** 95 against 48 of 96, only `whole` passed 47, only `files` none. **On kinds never practised we found no clear difference:** 57 against 54 of 72, only `whole` passed 7, only `files` 4. By kind, `whole` is ahead in 4 of 7 and `files` in 1.
- **In the new kinds neither shows judgement.** `poison_job` says nothing: the untrained student passes all 24 too. For the other two see below.
- **Not all of it is about doing live work again.** 23 of the 50 problems between them come from `held_lock`: a forgotten lock that a copy of the disk does not have. We had said so before.
- **Not clearly better than one simple rule.** "Continue, and do it again only if the machine refuses" passes 144 of 168 without looking at the machine. `whole` has 152; only `whole` passed 13, only the rule 5, p = 0.10, a comparison we had not planned. A rule with the fixed list for `held_lock` would reach 156, partly on paper, and `whole` stays below it.
- **168 problems are not 168 pieces of evidence.** Within a kind nearly all attempts are one pattern of commands. What separates the two students is three mechanisms: `export_job`, `unsent_buffer` and `held_lock`.
- **Trained again from another start, the gap is there again:** 144 against 91, only `whole` passed 56, only `files` 3. It lies in the practised kinds again, both students are weaker in the new ones, and this `whole` is exactly as good as the simple rule above ([the repeat](follow-up.md#3-does-the-result-repeat)).
- One small model, two training runs for each arm, problems written by us. That full copies train better agents in general does not follow.

**Why the lesson did not carry over.** We read the answers of the student of the whole copies in the two new kinds.

Taught by copies of the disk, the model restarted work that was still running in 43 of 60 problems, against 5 of the other student.

In `leader_lease` a role has to move to another node. If the holder is alive it must hand over, otherwise its open work is sent twice. In the four failed problems the student read "I hold the role, 9 item(s) in hand" (or 3, or 5) and then forced the change all the same. What it did depended less on the answer than on which command it had looked with. After `role status` it forced in 14 of 16 cases: in 10 the holder was gone and that was right, in 4 it was alive. After `svc status`, which shows the same words, it passed 8 of 8. That is a look that no lesson had taught it. We do not know why it did better with it. The rest is what a learned chain of commands looks like, and not somebody who asks "is it alive?".

In `sign_off` a mailing needs a signature, and a crew that waits for it. The student looked at the list of signatures, signed, and said DONE. That is right if a crew is waiting, 11 of 12, and leaves the mailing unsent if none is, 10 of 12. In none of the 24 problems did it ask whether a crew was there. The student of the disk copies asked in 17 of 24, but mostly could not use the answer. No lesson showed a problem that needs two right commands of two different tools.

**Did one instruction help?** The untrained student with the whole lesson in its instructions passes 49 of 168, no more than without it ([follow-up](follow-up.md)). An untrained student rarely acts, so we also told the student of the disk copies: 104 in place of 102, and it did live work again as often as before, 44 against 43 of 60. Three other wordings for the untrained student gave 46, 53 and 58 ([all of it](tell-more.md)).

**What we expected.** `files` does live work again more often: yes. It loses most on live problems: yes, 17 against 55 of 60. No difference on `wrong_config`: yes, 24 and 24. `files` fails nearly all of `held_lock`: yes, 0 of 24. "On dead problems `files` may well be better": **no**, 37 against 49 of 60, and without `held_lock` 37 against 38 of 48.
