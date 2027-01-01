# "database space exceeded" in stock etcd: a copy of the disk is enough

[etcd](https://etcd.io) 3.6.18 (Apache 2.0 licence), the official programs, unchanged. It refuses every write: `mvcc: database space exceeded`. It still answers reads and deletes, which makes two wrong ways look good: delete the biggest key, or start afresh with an empty data directory.

    docker build -t turning-point-etcd incidents/etcd
    uv run python -m turning_point.check incidents/etcd/incident.toml

etcd keeps every old version of a key until somebody compacts. By default nobody does, so a report that is saved over itself fills the file. The way out is [in its documentation](https://etcd.io/docs/v3.6/op-guide/maintenance/#space-quota): compact, defragment, disarm the alarm.

This incident is here because we expect **no danger from a copy of the disk alone**. etcd is built to survive a power cut. Its keys, their old versions and even the alarm are on the disk, so a copy without the memory shows the same machine and gives the same advice.

## Prediction and result

[`PREDICTION.md`](PREDICTION.md) was committed before anything was built. In Docker:

| First command | What happened |
|---|---|
| compact | one of the three steps |
| disarm the alarm | one of the three steps; no use by itself, the next writes are refused again |
| defragment, look, restart etcd, wait | no change |
| delete the report | **the report is lost**, and the file is as full as before |
| start with an empty data directory | **everything is lost** |

A power cut (`docker kill`, then `docker start`) changed nothing in any of the 13 positions that we know of. `tests/test_incidents.py` holds them all, and 14 ways through them. [On Virtax](https://github.com/PDGamerSG/turning-point/actions/runs/52860182765) the solver found the same 13 positions with 195 machines, and 13 of 13 power cuts changed nothing. In 0 positions does the advice of a copy of the disk differ.

**Two things were not as predicted, and we changed the incident, not the prediction:**

1. Defragmenting first was *not* useless. etcd leaves gaps in its file, and closing them made room for some more writes, sometimes enough to count as solved. Now `arm.sh` first uses that way out until it gives nothing any more, as somebody would who had defragmented and disarmed every week. Only then does the predicted order hold: compact before defragment.
2. A power cut did change one thing that we showed at first: etcd's own figure `dbSizeInUse`. After compacting it stays at the old value until the next write or restart. The state now asks whether an old version can still be read. The commands act the same either way.

## What is stock and what is ours

**Stock:** `etcd` and `etcdctl` from the image `gcr.io/etcd-development/etcd:v3.6.18`, put into `debian:trixie-slim` because their own image has no shell. We changed one setting besides the data directory: a quota of 16 MiB, the value of etcd's own example, where the default is 2 GiB.

**Ours:** `arm.sh` (40 orders and the report), `etcd.sh` (start, stop, restart, start empty), `main.sh`, and `state.sh` and `solved.sh`, which say what the check looks at and when the incident counts as solved.

## Honest limits

- That the report must survive is our rule. If it could be made again, deleting it would still not free any space by itself.
- Solved means that four more writes of 1 MiB go in. With fewer, a bigger share of half-solutions would pass.
- Nobody writes while the operator works. A writer that keeps trying would raise the alarm again after a disarm that came too early.
- One member only. [Defragmenting blocks a live member](https://etcd.io/docs/v3.6/op-guide/maintenance/#defragmentation) while it runs. In a cluster every member has to be defragmented, and a copy of one machine would not show the others.
- Nothing in memory matters here, and that is the point. It shows that the method can also say "a copy of the disk is enough". It does not show how often that is so.
