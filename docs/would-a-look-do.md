# Would a careful look do?

Written on 31 December 2026, 10:04 Indian time, before the commands below were run for this page.

The fairest objection to rehearsing in copies: somebody who looks first does not need it. So we run the standard commands on every live incident, and the same ones in a copy of its disk alone. They are in [scripts/looks.py](../scripts/looks.py): the process list, the list of sessions and what each waits for, the job table, the logs, and what the program tells about itself.

**How we read it.** *Shown*: a command names the work that would be lost. *Hinted*: something differs from the disk copy, but the reader must know what it means. *Not shown*: nothing differs, or nothing points to the work.

**We expect:** shown in all PostgreSQL incidents, in Redis and in restic. Hinted in Graphile Worker, where the job table looks the same whether the worker is inside the job or dead, and only an open connection to the partner gives it away. Hinted at best in Mosquitto: the broker tells how many messages it stores, not which, nor for whom. In etcd nothing is at risk in memory, so there is nothing to see. Our own six show it in our own tools, because we built those tools to show it.

**A second run, 10:08.** In the first one we listened to Mosquitto's own numbers for 2 seconds. It publishes them every 10, so we heard nothing. That was our mistake and not the broker's, so we listen for 13 now. And one copy of Redis did not come up. The script now keeps its log and looks all the same. All outputs below are from the second run ([run](https://github.com/PDGamerSG/turning-point/actions/runs/52902791331), [every output](../results/looks)). There Redis came up in both copies. Why it did not the first time we do not know.

## The answer: mostly, yes

| Live incident | What a standard command shows | |
|---|---|---|
| PostgreSQL, forgotten delete | `pg_stat_activity`: a session waits for a lock with `delete from orders` | **shown** |
| PostgreSQL, which session to end | the payout run waits, and for whom | **shown** |
| PostgreSQL, batch that waits | the batch is there and waits for the console | **shown** |
| Redis refuses writes | `INFO persistence`: `rdb_changes_since_last_save:36`, last save failed | **shown** |
| restic, the lock | the process list: a backup is running | **shown** |
| Graphile Worker | the job table and the log say the same in both copies. An open connection from the worker to the partner's port is the sign | hinted |
| Mosquitto | the broker remembers one client that is not connected, and stores 39 messages. In the disk copy it is 36, but on the live machine nobody has that number to compare with. That three of them are orders, it does not say | hinted |
| etcd | the alarm. Nothing is at risk in memory | nothing to see |
| our own six | our own tools name the work, for example "alive, paused at row 327 of 436" | shown, because we built them to |

It came out as we expected. In no live incident of ours was there nothing to see at all. So we have no example in which only a rehearsal could have told.

## What a rehearsal adds to a look

- **It does not depend on somebody looking, or on where.** Each of these signs is in a different place. The person has to know that place, and has to think of it before the command.
- **It says what follows.** The list shows a waiting `delete from orders`. That the harmless commit lets it loose is for the reader to work out. A small model that had the list on its screen mostly did the right thing without ever naming the delete ([trial](agents-with-a-gate.md)).
- **It corrects a rehearsal on the disk alone.** Somebody who is careful and tries the command in a copy of the data sees it succeed. In that copy the sign is gone: no session, no process, no unsaved change. This is the trap we built the project around.

A look is cheaper and should come first. If you know where to look and understand what you see, you do not need this.
