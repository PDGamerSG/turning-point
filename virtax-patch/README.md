# A copy keeps the clock of its point

A backup can give up before anyone tries a command. The
[earlier run](../docs/what-a-copy-changes.md) found that restic lost its lock
in a copy of a 24 minute old point. The copy had skipped 24 minutes on the
wall clock. Its uptime had barely changed.

[This patch](keep-clock.patch) lets a whole copy start at the time of the
point. It is off by default. The [predictions](PREDICTION.md) came first.

## Two PostgreSQL servers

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

## A live backup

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

## Tests

With the patch, 1,551 of Virtax's own worker and VMM tests pass, and 191 are
ignored as in Virtax itself. We ran them in Docker on Arm, where no test needs KVM.

## How it works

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

## Run on a disposable single node

The [clock workflow](../.github/workflows/clock.yml) uses two free x86-64
Ubuntu runners. The build has 22 minutes. The proof has 38 minutes including
cluster setup and cleanup. The build passes the two binaries, checksums and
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
./virtax-patch/install.sh restore
```

Use an empty worker. Keep other jobs off it throughout. The installer saves
the originals in `/var/lib/virtax/clock-original`. It stops the worker,
ends its spare VMMs and starts the new programs. A new guest must answer.
The installer compares the running worker and every VMM with the build.
It leaves the storage and speaker services running. Restore uses the same
empty-worker checks. It needs no build directory.

## Read the proof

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
