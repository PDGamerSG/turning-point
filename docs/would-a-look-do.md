# Would a careful look do?

Written on 31 December 2026, 10:04 Indian time, before the commands below were run for this page.

The fairest objection to rehearsing in copies: somebody who looks first does not need it. So we run the standard commands on every live incident, and the same ones in a copy of its disk alone. They are in [scripts/looks.py](../scripts/looks.py): the process list, the list of sessions and what each waits for, the job table, the logs, and what the program tells about itself.

**How we read it.** *Shown*: a command names the work that would be lost. *Hinted*: something differs from the disk copy, but the reader must know what it means. *Not shown*: nothing differs, or nothing points to the work.

**We expect:** shown in all PostgreSQL incidents, in Redis and in restic. Hinted in Graphile Worker, where the job table looks the same whether the worker is inside the job or dead, and only an open connection to the partner gives it away. Hinted at best in Mosquitto: the broker tells how many messages it stores, not which, nor for whom. In etcd nothing is at risk in memory, so there is nothing to see. Our own six show it in our own tools, because we built those tools to show it.

**A second run, 10:08.** In the first one we listened to Mosquitto's own numbers for 2 seconds. It publishes them every 10, so we heard nothing. That was our mistake and not the broker's, so we listen for 13 now. And one copy of Redis did not come up. The script now keeps its log and looks all the same. All outputs below are from the second run.
