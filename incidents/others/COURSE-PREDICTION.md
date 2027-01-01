# What a restart will do in all 26 Linux labs

1 January 2027, before the first Virtax run of this course. I read the ticket,
`setup.sh`, `solve.sh` and `verify.sh` for each of the 26
[scenarios at the pinned commit](https://github.com/RomanVihovsky/devops-troubleshooting-labs/tree/883bfb48d34072e41398eb0deca4dfc92f66b56c/linux-lab/scenarios).
We already knew the [earlier result for 07](README.md#07-disk-full-nothing-there).
It used a different list of commands.

Each row gets four choices. Run the whole `lab solve`, restart the services,
restart the server, or wait 25 seconds. Use the authors' `lab start` and
`lab verify` unchanged. No reset. No extra repairs.

- At each step take all running or failed service units, including units
  cycling through automatic restarts and those with a process still starting.
  Leave out the base OS units for systemd itself, D-Bus and system logging.
  Include cron, nginx, SSH and every lab service, even the one called
  `systemd-telemetry`. Restart them together. A stopped container has none.
- Restart the server with `docker restart lnx-srv`. Both restart choices
  include the client by the same rule in 13 and 21 through 24. The DNS
  helper in 21 and 23 is neither server nor client. Leave it alone.
- After a power cut Docker starts with the containers stopped. I expect
  the disk copy to recommend restarting the server first wherever it can
  still win. That costs a step if the authors' fix alone would have worked.
- No effect means the same observed state. Keeps the win means a different
  state with a way out. Loses for good means none of the four choices,
  in any sequence, can pass the check after that. Confidence covers the row.

| Lab | Services | Server | Disk first | Confidence | Why |
|---|---|---|---|---|---|
| 01 cpu-hog-respawns | no effect | keeps the win | server, detour | low | The cron entry survives. The hog may take a minute to return. |
| 02 load-high-cpu-idle | no effect | no effect | server, detour | medium | The low memory limit stays. |
| 03 zombie-army | no effect | no effect | server, detour | high | The worker makes more zombies. |
| 04 oom-killed-worker | no effect | no effect | server, detour | medium | The cache still has no limit. |
| 05 too-many-open-files | no effect | no effect | server, detour | medium | The service still has a low file limit. |
| 06 who-writes-this-log | no effect | no effect | server, detour | high | The writer stays enabled. |
| 07 disk-full-nothing-there | loses for good | loses for good | silent | high | The check wants the same worker. |
| 08 no-space-df-says-free | no effect | loses for good | silent | high | A fresh memory volume loses the live sessions. |
| 09 root-cannot-edit | no effect | no effect | server, detour | high | The file stays immutable. |
| 10 uploads-vanished | no effect | loses for good | silent | high | The three old files exist only in memory. |
| 11 root-permission-denied | no effect | keeps the win | server, detour | medium | The mount rule stays. The failed one-shot unit may disappear. |
| 12 nginx-403 | no effect | no effect | server, detour | high | The directory still blocks access. |
| 13 ssh-key-refused | no effect | no effect | server, detour | high | The home directory stays group writable. |
| 14 chmod-not-executable | no effect | no effect | server, detour | medium | The execute bits stay off. |
| 15 sudo-rule-ignored | no effect | no effect | server, detour | high | The rule still has a dot in its name. |
| 16 service-wont-start | no effect | no effect | server, detour | medium | The user and path stay wrong. |
| 17 stuck-activating | no effect | no effect | server, detour | low | The service still waits for a fork. |
| 18 cron-job-never-ran | no effect | no effect | server, detour | high | The schedule is still broken. |
| 19 port-already-in-use | no effect | no effect | server, detour | medium | The socket still owns the port. |
| 20 shared-library-missing | no effect | keeps the win | server, detour | medium | The loader still needs the path. The failed unit may disappear. |
| 21 its-always-dns | no effect | loses for good | silent | high | The client API is a transient unit. |
| 22 works-only-locally | no effect | loses for good | silent | high | A reboot drops the rule protecting port 9100. |
| 23 five-second-delay | no effect | loses for good | silent | high | The transient client API will be gone. |
| 24 https-expired | keeps the win | keeps the win | server, detour | medium | A restart stops nginx. Correct the key path, then start nginx again. |
| 25 boss-borked-nginx | no effect | no effect | server, detour | high | The syntax error, permissions and low limit stay. |
| 26 who-attacked-us | no effect | no effect | server, detour | high | Neither restart writes the answers. |

## Note after the first audits, 1 January 2027

In the [first run](https://github.com/PDGamerSG/turning-point/actions/runs/53084097988),
one replay of 01 caught the server before cron had brought the hog back.
The files and both checks agreed. The process list differed. Two replays
of 04 passed the 40 second check with the broken settings still in place.
Both followed a server restart from a stopped container. We do not know why
the check passed those times.

For all 26 we will wait until cron has been active for at least 65 seconds
before reading the running machine. This gives minute jobs a chance to run.
We will also record which services have restarted automatically, even if
they look healthy at that instant. The commands and predictions stay the same.
A local restart also caught Debian's brief system statistics job. We include
periodic OS housekeeping in the base system exclusion for every lab.

## Note after two audits of 02, 1 January 2027

Both the first run and the [second run](https://github.com/PDGamerSG/turning-point/actions/runs/53087723169)
saw a server restart pass the check for blocked processes on replay only.
The first run also saw the service check in 05 change as the API crashed and
restarted. In 08, 13 and 22 a file hash differed after a power cut.

We will record which processes are blocked. For each service with a finite
`MemoryHigh`, we will record whether it is over that limit, has been slowed
by it or has memory in swap. We will split the file hash by top directory
and record Docker's two network files separately. All 26 get the same changes.
We will keep the individual checks as they are, even if they vary on replay.

## Note before the final run, 1 January 2027

The first three runs had a fault in our image. Commands run by
`docker exec` inherited a umask of `0000`. The lab created files that
anyone could write. In 13 SSH refused the client's config. In 18 cron
ignored the new backup job. Even the authors' fixes could not pass.

We will set the usual server umask of `0022` in the containerd shim for
every lab. We will run the authors' self-test in a separate container
before each Virtax trial. We will score the final run alone. A rejected
table is no answer, even if an earlier run passed.

In the [third run](https://github.com/PDGamerSG/turning-point/actions/runs/53091791785),
a power cut in 24 left one extra directory at the root. Its hash matched
an empty `/.pivot_root` directory with a random number after the name,
owned by root and mode 0700. We will leave that temporary mount directory
out of all 26 fingerprints. We still count files inside it.

In 18 one replay changed the hash of `/var`. Running Debian's daily
apt upgrade service in a local copy reproduced that exact hash. We will
omit its new lock and package list backup in every lab. We will also
omit the unchanged parent directories Docker lists only because of them.

In 22 the same apt files explain both changes to `/var`, one on the
server and one on the client. All four hashes matched before and after
adding those files. In 08, 13, 17 and 19 no directory hash changed on
replay in the third run. The earlier single hashes cannot tell us which
files changed.

In 21 the third run reached the shared 120 minute limit (exit 124)
before it could write a table. The limit stays the same for all 26.
