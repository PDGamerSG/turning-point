# A copy keeps the clock of its point

Written before the first run. Start one live restic backup. Take one whole point.
Use the default and the requested clock on the same worker. Keep the same
hostname in both. Never set the time inside a guest.

The jump is the change in wall time minus the change in monotonic time since
the original reading. Measure it inside the guest. Allow three seconds for
delivery and sampling. Compare with actual elapsed time, including startup.
The ages below are targets. Uptime should count only time spent running.

| Reading | Wall time | Jump | Backup |
|---|---|---|---|
| Original | Host time | Zero | Running, three snapshots, one lock |
| At once, default | Host time | Time away, still small | Running |
| At once, keep | Point plus running time | Zero | Running |
| 1 minute, default | Host time | About a minute | Running |
| 1 minute, keep | Point plus running time | Zero | Running |
| Same kept copy after a 10 second pause | Still on its own clock | Zero | Running |
| Kept child of that copy, held 10 seconds before capture | Parent time at the pause plus child running time | Zero | Running |
| 24 minutes, default | Host time | About 24 minutes | Gives up |
| 24 minutes, keep | Point plus running time | Zero | Saves the day |

Only follow the last pair to the end. Within six minutes the default copy
should report "failed to refresh lock in time". It should leave three snapshots
and the day's folder. The other copy should have four snapshots, a saved
snapshot in the log and no day left to upload. Both should release the lock.
The earlier copies can close after the reading. These are predictions.

## Two PostgreSQL servers

Added on 31 December 2026, before this part was run on a patched worker. On an
unpatched one we had already seen a copy, opened 78 seconds after its point, end
the connection between a primary and its standby.

| Copy of the point | Default clock | Kept clock |
|---|---|---|
| at once | jumps by a few seconds, replication goes on | no jump, goes on |
| 90 seconds old | jumps by about 90 seconds, replication ended | no jump, goes on |
| 3 minutes old | jumps by about 3 minutes, replication ended | no jump, goes on |
