# Two patches to Virtax 0.1.28

Both exist because of something a rehearsal needs: a copy that goes on exactly as the original would. The first
changes nothing for anybody who does not ask for it. The second is a new version of the cluster's rules, and there is
no way back from it. They apply one after the other.

1. [A copy keeps the clock of its point](#a-copy-keeps-the-clock-of-its-point): [`keep-clock.patch`](keep-clock.patch)
2. [A copied network keeps its addresses](#a-copied-network-keeps-its-addresses): [`network-apart.patch`](network-apart.patch)

A third patch stands apart, for Virtax 0.1.30: [Bring back a control node that lost its disk](fence/README.md).
It repairs no fault of Virtax. When a control node lost its directory,
[Virtax's manual](https://docs.virtax.dev/setup/backups.md#one-control-node) says to leave it stopped, not to start it
with an empty directory, and to contact the Virtax team. The patch is for the step the manual leaves to that team.

## A copy keeps the clock of its point

A backup can give up before anyone tries a command. The
[earlier run](../docs/what-a-copy-changes.md) found that restic lost its lock
in a copy of a 24 minute old point. The copy had skipped 24 minutes on the
wall clock. Its uptime had barely changed.

[This patch](keep-clock.patch) lets a whole copy start at the time of the
point. It is off by default. The [predictions](PREDICTION.md) came first.

### Two PostgreSQL servers

A primary and a standby that follows it, stock PostgreSQL 17 with its default
limit: a replication connection that was silent for 60 seconds is ended. Both
were captured at one instant. That instant was opened six times on a Virtax
0.1.28 with this patch. [A free runner](https://github.com/PDGamerSG/turning-point/actions/runs/52975458392)
repeated it with the same six ends.

| Age of the point | Clock of the copy | Clock jumped by | Replication |
|---|---|---|---|
| 0 s | as Virtax sets it | 1 s | goes on |
| 13 s | of the point | 0 s | goes on |
| 90 s | as Virtax sets it | 90 s | **ended** |
| 103 s | of the point | -1 s | goes on |
| 180 s | as Virtax sets it | 181 s | **ended** |
| 192 s | of the point | 0 s | goes on |

Nothing was silent in the original. So without the patch every copy older
than a minute says something false about it. [Output](../results/clock/postgres.txt),
from [`prove_clock_group.py`](../scripts/prove_clock_group.py).

```python
ordinary = await engine.open(point)
kept = await engine.open(point, keep_clock=True)
```

### A live backup

One point of a running restic backup, opened at three ages on
[a free GitHub runner](https://github.com/PDGamerSG/turning-point/actions/runs/52969519004).
All nine clock readings and both ends were as predicted.
[Output](../results/clock/restic.txt).

| Copy | Clock jumped by | The backup |
|---|---|---|
| 60 seconds old, default | 60.13 s | still running when we closed the copy |
| 60 seconds old, kept | 0.02 s | the same |
| the same kept copy after a pause of 10 seconds | 0.04 s | the same |
| a copy of that copy | 0.02 s | the same |
| 24 minutes old, default | 1,440.16 s | **gave up**: `failed to refresh lock in time` |
| 24 minutes old, kept | 0.02 s | **saved the day** |

### Tests

With the patch, 1,551 of Virtax's own worker and VMM tests pass, and 191 are
ignored as in Virtax itself. We ran them in Docker on Arm, where no test needs KVM.

### How it works

The engine puts the label `virtax-keep-clock=true` on the new machine alone.
A stock worker ignores it. The worker can read labels in the cluster record.
The VMM gets a smaller machine record with no labels. So two programs change,
`virtax-worker` and `virtax-vmm`. Two flags travel on their private connection.
The public API, SDK and guest kernel module stay the same.

1. When the processors stop, the VMM notes the time. A caller's capture
   saves it in an optional field in the point. A long wait before capture
   adds no time. Writing the guest page here could change a pending carry.
2. The worker checks the label and the source. Only a listed point of a
   different machine qualifies. On a carry the VMM gives Linux the saved
   time. If a resume is still pending, Linux takes the later of both times.
   The VMM supplies the same time in both places. It still changes the
   generation, increments the sequence and gives fresh random bytes.
3. The copy counts running time with the host's monotonic clock. A pause
   stops that count. On resume Linux gets the time at the pause. A new
   capture passes that time on, plus any time the copy has run since.
   Ask again on each copy. An ordinary child gets host time.

Old points have no saved time. They use host time. A boot, a disk-only copy,
a wake from hibernation and a live move all keep the released behaviour.
A wake or move returns even a kept copy to host time. Virtax already puts
back the TSC and KVM clock on x86-64. The patch leaves that code alone.

The first timestamp comes from the host. The VMM cannot see a clock set
by hand inside the original. Linux sets the time in a work queue. Delivery takes
time and a program can run before that work finishes. This is for isolated
OCI machines with the Virtax guest module. It gives no guarantee for EFI,
external services or a guest that sets its own time again. Outside clocks
keep going. A certificate can look too new. A token can look valid after
the issuer has stopped accepting it.

## A copied network keeps its addresses

A machine that is started from a point may have the address of its original, but
not while the original has it. So a copy of several machines gets new addresses,
and every connection between them dies. The usual way around it puts something
into each machine: an overlay network, address translation, an agent. We had
[one too](../turning_point/engine/group.py).

With [this patch](network-apart.patch) a copy of a network has the addresses of
its source, at the same time as the source and as every other copy. Nothing is
put into the machines, so any image will do, and running machines of somebody
else's too.

### How a copied network works

Virtax already keeps address spaces apart. A network that is connected to an
EVPN fabric has a scope of its own, and the packet programs look for a machine
by scope and address. Their source says it: "Two nets of two scopes may have one
address, and nothing of the one reaches the other." Only the rules around it ask
for a real fabric. So the patch is small: about 200 lines without its tests.

- The last 1,048,576 network numbers, from `0xF00000`, name no routed network
  any more. A network with such a number is **apart**: a scope of its own, and
  connected to nothing.
- Its range may be the cluster's own. Its machines go on any worker whose build
  keeps scopes. No session with a fabric is needed.
- No speaker is told of it. Nothing that comes from a fabric is looked for in it,
  and what its machines send elsewhere is dropped.
- The host's own services ask which machine is at an address. They get the machine of
  the cluster's own network, never a copy with the same address.
- The gateway's address is never given to a machine of such a network.
- It is a new version of the cluster's rules, number 16. Virtax raises these by
  itself once every node has known them for an hour. Our installer shortens that to
  five seconds. Until then every number is a fabric's, as before. The raise waits as long as a connected network has a number
  from `0xF00000` up, because it would be cut off. We saw both on real Virtax: with
  the released ingress program, and with such a network left over, the rules stayed
  at 15. Virtax does not say yet that such a network is the reason.
- Names are answered inside each copy, by Virtax's own name server. That took two
  changes. The server listened on every device of a host without a fabric, so it
  could not listen in a second scope. And the device for names had no address, so
  Linux dropped the questions wherever `rp_filter` is 2, as on Ubuntu. Questions
  for other names are never passed on: that would be a way out.
- Names are answered in time. Virtax looked once a second whether a network had
  got its device for names. A copy that goes on at once had already asked by then,
  the question was lost, and Linux asks again only after five seconds. Now it is
  looked for a hundred times a second while it is missing. And in such a network a
  name counts as soon as its machine is to run, because all of them start together.
- **A fault of Virtax 0.1.28 that this uncovered.** The device for names was a tap.
  A tap has no hardware address of its own at first, and `udev` can write one over the
  address that Virtax gives it. Until Virtax looks again, a second later, the kernel
  takes every question for another computer's and drops it without a word. In 8,053
  copies this happened 9 times, and packet captures of all 9 show it. On the overlay
  inside the guests it happened in 0 of 4,988, and with the cure below in 0 of 8,314. By the code it concerns
  every connected network in its first second. We saw it only on a build with this patch, and
  [reported it](https://github.com/boxd-sh/virtax/issues/3270). Now the device is of a kind that has its address from
  the start, as Virtax's other devices have.

The caller asks with what is there already, `virtax.Evpn(vni=...)` and any route
target. No field is new, in the API or the SDKs. [`apart.py`](../turning_point/engine/apart.py)
does it, and tries another number if one is taken.

### What it allows

```sh
uv run python -m turning_point.check incident.toml --own-network --machine db=ID --machine desk=ID
```

Running machines that work together are paused together, captured, and resumed
when all their points are ready. For the small machines of our proofs that is
about a second. Big ones that write much stand still for longer. Virtax tells only
when a point is ready, not when its instant is over. However the check ends,
Ctrl-C and a closed terminal included, it resumes them first, and names any that it
could not. If it is killed with `SIGKILL`, a second process that it started before
resumes them. Only a crash of the computer it runs on leaves them paused. If somebody else resumes one of them meanwhile, there is no result. Then
every command is tried on copies of all of them, with their
addresses, names and open connections.
[`prove_check_group.py`](../scripts/prove_check_group.py) does that to two
machines from two official images, with nothing of ours in them.

### Others who copy networks

Samewire and Ramify, two entries of this hackathon, also copy running machines
that keep their addresses, on an unchanged Virtax and with packet programs of
their own beside it. Multiverse, Parallax and vx-ramify translate addresses
inside each guest. We read their pages, not all of their code. What is ours is
the shorter way: the scopes that Virtax has already.

### What it does not do

- **There is no way back, and no way on.** Use a cluster that you can throw away.
  Virtax 0.1.28 knows rules up to 15, so it cannot take over a cluster with our
  rules 16. **Never give such a cluster 0.1.29 or later.** Since 0.1.29 Virtax has
  [rules 16 of its own](https://github.com/boxd-sh/virtax/releases/tag/v0.1.29), and
  they are other rules: they say how long a machine that stops keeps its memory.
  A node looks only at the number. By the code it would not refuse the cluster,
  and would take our networks for those of a real fabric. We did not try it.
- **For 0.1.28 only.** [`apart.py`](../turning_point/engine/apart.py) asks the cluster
  for its build and refuses every other one, before it pauses or copies anything.
  Until 1 January 2027 it asked only for rules 16, and a plain 0.1.29 has those too.
- **It takes numbers away from fabrics.** Somebody whose fabric uses a number from
  `0xF00000` up cannot connect that network once the rules are raised. A cluster
  that has one already stays at rules 15. For Virtax itself a kind of
  network of its own would be better. It needs a new field in the API and the
  SDKs, and we did not want to change those.
- A question for a name that is on its way at the instant is lost. The engine waits
  until it was asked again, up to five seconds. It sees that with glibc, as in
  Debian and Ubuntu, but not with musl, as in Alpine.
- We ran it on one worker. The programs carry scopes between workers too, but we
  did not try that with this patch.
- A public port cannot lead to a machine on such a network. Virtax has that rule
  for every network with a scope.
- On a worker without a fabric, programs of the host itself can no longer ask the
  gateway's address for names. Machines can.
- The copies hold the secrets of their originals, as every whole copy does.

## Run on a disposable single node

The workflow [patch](../.github/workflows/patch.yml) uses free x86-64 Ubuntu
runners: one to build, and a fresh one for each proof. The build passes the
four programs, checksums and
licence files to the proof job. There is no need for a cluster key in GitHub.

Run the commands below from the project root in separate Actions steps.
The image and cluster scripts write variables to
`GITHUB_ENV` for later steps. The proof runner needs KVM. The build needs
rustup, a C toolchain, kernel headers, libelf, zstd and curl.

```sh
./virtax-patch/build.sh
uv sync --locked --extra virtax
./scripts/room-image.sh incidents/restic
./scripts/install-virtax.sh
./virtax-patch/install.sh
uv run --no-sync python -u scripts/prove_clock.py
```

Use an empty single-node cluster that you throw away afterwards. There is no
restore: the new programs raise the cluster's rules, see above. Keep other jobs
off the worker. The installer stops it, ends its spare VMMs and starts the new
programs. It compares the running programs with the build, a new guest must
answer, and the cluster must have raised its rules to 16.

`./virtax-patch/build.sh test virtax-cluster` runs Virtax's own tests of a
package with both patches in place. The workflow does it for the three packages
that the patches change.

Until 1 January 2027 the worker's tests were sometimes red on GitHub's runners:
20 or more of them could not make their disks. In [a run that logged the reason](https://github.com/PDGamerSG/turning-point/actions/runs/53132115367/job/164530810197)
Linux could not allocate memory to start `e2fsck` or `tune2fs`. Our build script
had set a stack of 64 MiB for the compiler, and the tests got it too, for each of
their 570 threads. Now only the compiler gets it. The tests that need root run one
at a time, because two that remove large folders within a time limit slowed each
other down. All 1,316 tests of the worker that we run passed on the first try in
the first three runs ([1](https://github.com/PDGamerSG/turning-point/actions/runs/53134934983/job/164539557440), [2](https://github.com/PDGamerSG/turning-point/actions/runs/53138037605/job/164549249600), [3](https://github.com/PDGamerSG/turning-point/actions/runs/53143223883/job/164565486890)). We did not change or skip a test. What we cannot say: the old
setting passed most of the time too, and in three runs without our patches we did
not see the failure. So a few green runs do not show that it never comes back.

### Read the proof

Both modes use one patched worker. Default rows exercise its stock clock
path. The script takes one point of the live restic incident. It opens
pairs as soon as possible and at 60 and 1440 seconds. It also pauses the
minute-old kept copy and makes one child from a second hold. Every copy
gets the original hostname. The script never changes a guest clock.

The [monitor](clock.c) starts before capture. It samples both clocks about
every 20 ms. Each row reads that same process through a pipe. All times
are in seconds. The jump is the change in realtime minus the change in
monotonic time. The largest step is signed. The table also shows the
host time, guest wall time, monotonic time, uptime, locks, snapshots and
whether restic is running. Allow three seconds for startup and sampling.

The last two copies run to the end. The default one must report a lock
timeout. The kept one must save day four. The incident restores the files
and checks their hashes. A wrong reading or outcome fails the job.

## Licence

The patch changes Virtax core code under **PolyForm Noncommercial 1.0.0**
with the Virtax Small Company Exception. See the
[Virtax licence and terms](https://github.com/boxd-sh/virtax/blob/v0.1.28/LICENSE).
The Apache licence of Turning Point does not cover that code.

Required Notice: Copyright (c) 2026 Azin Tech Operating Company B.V.
