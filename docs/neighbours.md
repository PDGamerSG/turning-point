# Two neighbours, read closely

[Placebo](https://github.com/nsatoshie-afk/placebo) and [vx-ramify](https://github.com/wellavelino/vx-ramify) are entries of the same hackathon and close to ours: all three try commands in whole copies of a broken machine. We read their public code on 31 December 2026: Placebo at `b18a001`, vx-ramify at `1a49e07`. We did not run either. They may have changed since.

| | Placebo | vx-ramify | Turning Point |
|---|---|---|---|
| Question | Which smallest cure makes the app well? | Which of the commands that were run are the repair? | What does every command lead to, and from where can nobody win any more? |
| Who proposes the commands | the tool, from a fixed set of six kinds of cure ([`session.py`](https://github.com/nsatoshie-afk/placebo/blob/b18a001/placebo/session.py)) | a person or an agent | the runbook: a list in a file |
| Search | from gentle to harsh, then the set is halved until nothing can be left out | delta debugging over the recorded commands, 32 trials unless told otherwise ([`ledger.go`](https://github.com/wellavelino/vx-ramify/blob/1a49e07/internal/fork/ledger.go)) | every command from every state, until no new state appears |
| After a command that did not help | the next cure starts from the frozen moment | each trial starts from the baseline | the state it led to is solved too, however many commands deep |
| Copy without the memory | one fresh start from the same disk, tried when no small cure was found | not in the code we read | from every state, with every command after it |
| Against chance | untreated copies beside it, three fresh confirmations | the whole and the shortened repair are run again | merged states entered another way, commands tried from lost states |
| Systems of several machines | no | **yes**, open connections included | no |
| Acts on the real machine | **yes**, after confirmation | **yes**, on request | no |
| Needs a description of the state from you | no, only a health check | no, only a check | yes |

**Where they are better.** Both repair the real machine and need less from the user: a health check is enough. vx-ramify handles several machines and keeps their connections. Placebo finds cures nobody listed, such as one connection among two hundred, and has untreated copies as a control for illnesses that pass by themselves.

**What we add.** They look for one way that works. We also say which commands take every way out, how many steps are left, and what somebody would have believed who only had the disk. That costs far more copies and a description of the state.

They could be used together: a cure found by Placebo is one more command for our list.
