# Two neighbours, read closely

[Placebo](https://github.com/nsatoshie-afk/placebo) and [vx-ramify](https://github.com/wellavelino/vx-ramify) are entries of the same hackathon and close to ours: all three try commands in whole copies of a broken machine. We read their public code on 31 December 2026: Placebo at `9a8a9ef` (31 December, 01:48 UTC), vx-ramify at `19bec76` (30 December, 23:28 UTC). What the table says did not change with their last commits: Placebo added its first runs on real Virtax, vx-ramify made its pages clearer. On the same day we searched the READMEs of 84 repositories that use Virtax and changed since 29 December. We found none that compares each step with a copy of the disk alone. One, forkpoint, also asks when it is too late: see below. We had missed it on that day. We did not run either. They may have changed since.

| | Placebo | vx-ramify | Turning Point |
|---|---|---|---|
| Question | Which smallest cure makes the app well? | Which of the commands that were run are the repair? | What does every command lead to, and from where can nobody win any more? |
| Who proposes the commands | the tool, from a fixed set of six kinds of cure ([`session.py`](https://github.com/nsatoshie-afk/placebo/blob/b18a001/placebo/session.py)) | a person or an agent | the runbook: a list in a file |
| Search | from gentle to harsh, then the set is halved until nothing can be left out | delta debugging over the recorded commands, 32 trials unless told otherwise ([`ledger.go`](https://github.com/wellavelino/vx-ramify/blob/4148fa0/internal/fork/ledger.go)) | every command from every state, until no new state appears |
| After a command that did not help | the next cure starts from the frozen moment | each trial starts from the baseline | the state it led to is solved too, however many commands deep |
| Copy without the memory | one fresh start from the same disk, tried when no small cure was found | not in the code we read | from every state, with every command after it |
| Against chance | untreated copies beside it, three fresh confirmations | the whole and the shortened repair are run again | merged states entered another way, commands tried from lost states |
| Systems of several machines | no | **yes**, open connections included | yes, open connections included, since 31 December |
| Acts on the real machine | **yes**, after confirmation | **yes**, on request | no |
| Needs a description of the state from you | no, only a health check | no, only a check that also counts lost orders | yes |

**Where they are better.** Both repair the real machine and need less from the user: a health check is enough. vx-ramify handled several machines before us, and keeps their connections. Placebo finds cures nobody listed, such as one connection among two hundred, and has untreated copies as a control for illnesses that pass by themselves.

**What we add.** They look for one way that works. We also say which commands take every way out, how many steps are left, and what somebody would have believed who only had the disk. That costs far more copies and a description of the state.

A third one is close to our [gate for agents](agents-with-a-gate.md): [Already](https://github.com/Modemola/Virtax) runs a command in a memory copy, shows what it did, and on a yes lets the copy take the machine's place. It shows the effect of the command itself, up to three commands ahead. It does not say whether the incident can still be solved after it. For the forgotten delete its view would be enough: the orders are gone in the copy.

**[forkpoint](https://github.com/EternalZaeron/forkpoint) asks our question for one fix.** It copies a running stack of several machines at one instant, on two workers, and keeps a checkpoint after every step of a scenario that goes wrong. Then it tries one given fix from the checkpoints, and finds the last step after which it still helped. That needs few copies, about 8, and works for long scenarios. We try every listed command from every state, in every order, so we also find the ways out that take several commands, and which command closes them. For one fix and one line of events, theirs is the better tool.

[cohort](https://github.com/abhay-codes07/cohort) puts the capture of a group into Virtax itself, as one change that works completely or not at all. That is cleaner than ours: our check pauses the machines from outside, and has to make sure by itself that they go on. In return the connections between its machines do not survive in a copy, and in ours they do. It also uses rules 16 for its own change, so one cluster can have only one of the two patches. Virtax itself has other rules 16 since 0.1.29, so neither patch goes with 0.1.29 or later as it is.

Two more ask when it is too late, but about a run and not about commands. [noreturn](https://github.com/17291856/noreturn) finds a failure in a distributed system in one machine, and then the last moment at which taking all faults back would still have saved it. [Tipping Point](https://github.com/chanttales/Heisenbugger) does so for a flaky test. We read only their first pages.

For copies of a group of machines there are many neighbours: [the failover page](../incidents/failover/README.md#how-three-machines-become-one-room) names them.

They could be used together: a cure found by Placebo is one more command for our list.
