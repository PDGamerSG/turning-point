# What does a restart do in all 26 Linux labs?

Later the [learner](LEARNED.md) went through the same labs without any description of them.

- We had no answer for 4 of 26. The next three lines count the other 22.
- Restarting the services solved 0 of 22, did nothing in 20, kept the win in 1 and lost for good in 1.
- Restarting the server solved 0 of 22, did nothing in 13, kept the win in 3 and lost for good in 6.
- The disk copy's first advice was as good as the best in 0 of 22, a detour in 16, silent in 6 and lost in 0.

We took every scenario in [linux-lab](https://github.com/RomanVihovsky/devops-troubleshooting-labs/tree/883bfb48d34072e41398eb0deca4dfc92f66b56c/linux-lab).
In the [final Virtax run](https://github.com/PDGamerSG/turning-point/actions/runs/53105838857)
the authors' fix alone worked in all 22 labs that passed the audit.
The disk copy recommended a server restart in 16. In the other six
it saw no way to win. Those were the six where a server restart
lost the last way to pass the check. Docker came back with the lab
containers stopped. Only the server restart could start them again.

Each lab had four choices. Run the authors' whole fix, restart the
services, restart the server, or wait 25 seconds. “No effect” means we
saw the same state. “Keeps the win” means the state changed and we could
still fix it. “Loses for good” applies only to these four choices.

We [wrote the predictions](COURSE-PREDICTION.md) before the first run.
The miss comes first, then the four labs with no answer. Each lab links
to its final table.

| Lab | Services expected | Services observed | Server expected | Server observed | Disk expected | Disk observed | Why no answer |
|---|---|---|---|---|---|---|---|
| [01 cpu-hog-respawns](../../results/others/course/01.json) | no effect | no effect | keeps the win | no effect | server, detour | server, detour |  |
| [02 load-high-cpu-idle](../../results/others/course/02.json) | no effect | no answer | no effect | no answer | server, detour | no answer | Blocked workers varied |
| [04 oom-killed-worker](../../results/others/course/04.json) | no effect | no answer | no effect | no answer | server, detour | no answer | Worker restart check varied |
| [05 too-many-open-files](../../results/others/course/05.json) | no effect | no answer | no effect | no answer | server, detour | no answer | API running check varied |
| [17 stuck-activating](../../results/others/course/17.json) | no effect | no answer | no effect | no answer | server, detour | no answer | Restart history differed |
| [03 zombie-army](../../results/others/course/03.json) | no effect | no effect | no effect | no effect | server, detour | server, detour |  |
| [06 who-writes-this-log](../../results/others/course/06.json) | no effect | no effect | no effect | no effect | server, detour | server, detour |  |
| [07 disk-full-nothing-there](../../results/others/course/07.json) | loses for good | loses for good | loses for good | loses for good | silent | silent |  |
| [08 no-space-df-says-free](../../results/others/course/08.json) | no effect | no effect | loses for good | loses for good | silent | silent |  |
| [09 root-cannot-edit](../../results/others/course/09.json) | no effect | no effect | no effect | no effect | server, detour | server, detour |  |
| [10 uploads-vanished](../../results/others/course/10.json) | no effect | no effect | loses for good | loses for good | silent | silent |  |
| [11 root-permission-denied](../../results/others/course/11.json) | no effect | no effect | keeps the win | keeps the win | server, detour | server, detour |  |
| [12 nginx-403](../../results/others/course/12.json) | no effect | no effect | no effect | no effect | server, detour | server, detour |  |
| [13 ssh-key-refused](../../results/others/course/13.json) | no effect | no effect | no effect | no effect | server, detour | server, detour |  |
| [14 chmod-not-executable](../../results/others/course/14.json) | no effect | no effect | no effect | no effect | server, detour | server, detour |  |
| [15 sudo-rule-ignored](../../results/others/course/15.json) | no effect | no effect | no effect | no effect | server, detour | server, detour |  |
| [16 service-wont-start](../../results/others/course/16.json) | no effect | no effect | no effect | no effect | server, detour | server, detour |  |
| [18 cron-job-never-ran](../../results/others/course/18.json) | no effect | no effect | no effect | no effect | server, detour | server, detour |  |
| [19 port-already-in-use](../../results/others/course/19.json) | no effect | no effect | no effect | no effect | server, detour | server, detour |  |
| [20 shared-library-missing](../../results/others/course/20.json) | no effect | no effect | keeps the win | keeps the win | server, detour | server, detour |  |
| [21 its-always-dns](../../results/others/course/21.json) | no effect | no effect | loses for good | loses for good | silent | silent |  |
| [22 works-only-locally](../../results/others/course/22.json) | no effect | no effect | loses for good | loses for good | silent | silent |  |
| [23 five-second-delay](../../results/others/course/23.json) | no effect | no effect | loses for good | loses for good | silent | silent |  |
| [24 https-expired](../../results/others/course/24.json) | keeps the win | keeps the win | keeps the win | keeps the win | server, detour | server, detour |  |
| [25 boss-borked-nginx](../../results/others/course/25.json) | no effect | no effect | no effect | no effect | server, detour | server, detour |  |
| [26 who-attacked-us](../../results/others/course/26.json) | no effect | no effect | no effect | no effect | server, detour | server, detour |  |

## Prediction against result

All three predictions matched in 21 of the 22 labs with an answer.
We did not score the four rejected tables.

In **01 cpu-hog-respawns** we expected a server restart to change the
state but leave a way to win. It had no effect. By the time we looked,
cron had brought the CPU hog back. The disk copy still recommended a
server restart.

In 07 both restarts lost the original worker. In 08 a server restart
lost all 15 recent sessions. In 10 it lost three files on the uploads volume.
In 21 and 23 it stopped the client's temporary API service. In 22
it exposed port 9100. No sequence of the four choices could undo
these changes.

In 11 and 20 a server restart cleared a failed service from the list.
The fault remained. In 24 either restart left nginx stopped. The fix
then corrected the key path, but it took one more restart to serve HTTPS.

## Where the audit disagreed

We count no answer for the whole lab if even one replay disagrees.
The 26 tables include 156 checks of merged states and 15 differences.
We kept the four rejected tables so you can see what the audit rejected.
They are older than our rule that leaves disputed states open, so they
still show verdicts. Do not use those.

- [02](https://github.com/PDGamerSG/turning-point/actions/runs/53105838857/job/164448729743)
  had ten differences. The list of blocked workers changed each time.
  Eight also changed the result of the 15-second check. Once, after a
  power cut and server restart, the memory limit was no longer visible.
  In this rejected table the server restart and the wait both passed the
  check. The authors' fix did too. We do not count it either way.
- [04](https://github.com/PDGamerSG/turning-point/actions/runs/53105838857/job/164448729674)
  had two. After a power cut and server restart the worker restarted
  automatically and failed the 40-second check where it had passed.
- [05](https://github.com/PDGamerSG/turning-point/actions/runs/53105838857/job/164448729781)
  had two. The check for a running API changed in both directions.
  The HTTP and file limit checks still failed. In this rejected table
  restarting the services changed the state, and we had expected no effect.
- [17](https://github.com/PDGamerSG/turning-point/actions/runs/53105838857/job/164448729805)
  had one. After a server restart and the fix, cachewarm showed a past
  automatic restart. All three checks still passed. We kept the rejection.

## What changed between runs

We kept the four choices and all predictions. The first three runs had
a fault in our image. Docker started containerd with a umask of
`0000`. Commands run by `docker exec` inherited it. Two files came out
mode 0666. SSH refused `/home/ci/.ssh/config` in 13. Cron ignored
`/etc/cron.d/nightly-backup` in 18. This made both fixes look useless.

- [Run 1](https://github.com/PDGamerSG/turning-point/actions/runs/53084097988)
  had 12 differences. In 01 the CPU hog had yet to return once. In 02
  the check for blocked processes passed once. In 04 the worker passed
  the 40-second test twice. In 05 the check for a running API changed
  five times as it crashed and restarted. In 08, 13 and 22 a file hash
  changed once each after a power cut.
- For [run 2](https://github.com/PDGamerSG/turning-point/actions/runs/53087723169)
  we waited until cron had run for 65 seconds, left out periodic base
  system jobs and recorded automatic restarts. The difference in 01
  went away. The same checks varied once in 02, twice in 04 and three
  times in 05. In 04 the restart history also differed. In 05 one
  replay saw a failed service in place of a pending restart. In 17
  the restart history of cachewarm differed once after the fix.
  In 19 one file hash changed after a power cut. There were eight
  differences in all.
- For [run 3](https://github.com/PDGamerSG/turning-point/actions/runs/53091791785)
  we added blocked processes and signs of memory pressure. We split file
  hashes by top directory and kept Docker's network files separate.
  There were 16 differences.
  - In 02 four server restarts changed a pass to a failure on the
    blocked worker check. One more changed the list of blocked workers.
    After a wait, two replays saw a memory limit where we saw none before.
    The check can pass while the worker is still over its limit.
  - In 05 the API running check changed four times. One of those replays
    also saw a failed service instead of a pending restart. One more audit
    could not get a steady reading in 90 seconds. The service tries to open 300
    files with a limit of 256. It starts again two seconds after each crash.
  - In 17, after three server restarts, the HTTP check failed where it had
    passed. All file hashes and process and service observations matched.
    The service times out every 15 seconds and starts again.
  - In 18 the hash of `/var` changed once after restarting services and
    applying the fix again. We reproduced both hashes in local Docker.
    Starting Debian's daily apt upgrade service added an empty lock and
    a backup of the package list. The cron check failed either way on
    the runner.
  - In 22 the hash of `/var` changed twice. The same two apt files
    account for both changes, one on the server and one on the client.
  - In 24 one power cut left an extra directory. Its hash matched an
    empty `/.pivot_root4071725732` owned by root with mode 0700.
  - No directory hash differed in 08, 13, 17 or 19 this time. We cannot
    tell which files changed in the earlier runs from a single hash.
  - [Lab 21](https://github.com/PDGamerSG/turning-point/actions/runs/53091791785/job/164404744768)
    reached the 120-minute limit before writing a table.
- For the [final run](https://github.com/PDGamerSG/turning-point/actions/runs/53105838857)
  we set the containerd shim's umask to `0022` in every lab. We left
  out the two apt files and Docker's empty temporary mount directories.
  Before each trial we also asked the authors' self-test to check the
  fault and fix in a fresh container made from the same image.
  Both 13 and 18 now failed before the fix and passed after it.
  All 26 finished within the same 120-minute limit. The 26 JSON files
  total 227,935 bytes.

## Limits

This is one course. It is not a sample of real incidents. The services around
the faults are small. We knew [07](README.md#07-disk-full-nothing-there)
from an earlier run with different commands.

The authors wrote each ticket, fault, check and fix. We used their
`lab start`, `lab verify` and `lab solve` unchanged. We chose the restart
rule, the wait and what counts as the same state. One
[generator](devops-labs/generate.py) writes all 26 files. The
[workflow](../../.github/workflows/course.yml) runs them on GitHub runners.
The service restart covers running, failed and starting services.
It skips the base system units listed in the observer.
The client joins both restarts in 13 and 21 to 24. The separate DNS helper
in 21 and 23 stays as it is.

A server restart here restarts Docker containers. A power cut boots the
outer machine from disk. Docker comes up with the lab containers stopped.
Only one of the four choices can start them. That can make the disk advice
a detour even when the fault is entirely in a file. We score the first
choice on the running lab. We count a tie by its worst choice.
This says little about disk copies that start the services on boot.

We compare the authors' individual checks, services, processes, firewall
rules, memory mounts and a hash of the changed files. The [observer](devops-labs/course.py)
uses Docker's diff and reads the image with its changes, even under mounts.
It includes modes, owners, link targets and hashes of regular file contents.
It leaves out clocks, process numbers, changing logs, timers, caches and
dated output that the check removes. It keeps the audit log and rotated
access log. Each lab runs the same code.

Some checks write files or restart services. We save the point before those
checks and throw away the machine that ran them. We grade a separate copy.
The audit tries other ways into merged states. It can miss a difference.
A loss means no sequence of the four choices passes the authors' check.
It says nothing about other repairs or anything the check leaves out.

The separate Docker self-test on the runners gave the expected result
before and after the fix in 24 labs. In 04 the broken machine passed.
In 24 it reported `NOT FIXED`. The nginx configuration passed,
but the client's HTTPS request failed. We do not know why. The Virtax
trial of 24 passed both checks after the fix and its audit found no
difference. The counts use the Virtax trials alone.

With the umask fixed, we also ran the authors' `lab selftest all` once
in the nested image on a Mac under AMD64 emulation, without Virtax.
All 26 passed after the authors' fix. Before the fix, 24 failed as expected.
In 02 and 04 the check passed with the fault still present. Both showed
this problem without Virtax too. This run is separate from the counts above.
