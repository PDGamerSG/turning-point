# Restart the workers: three machines, and only the workers' memory knows what was withdrawn

Stock [Celery](https://docs.celeryq.dev) 5.7.0 on two machines, stock RabbitMQ 4.0 on a third. Support typed a refund of 9,000 euros in place of 90, withdrew it with `celery control revoke`, and sent the right one. Nothing is paid yet, because both workers are stuck: each waits for an answer of the payment provider that never comes. The runbook says: restart the workers.

    docker build -t turning-point-celery incidents/celery
    uv run python -m turning_point.check incidents/celery/incident.toml

A withdrawn task stays in the queue. The workers keep a list, in memory, of what they must not run, and a worker that starts asks the others for theirs. Celery's guide [says so](https://docs.celeryq.dev/en/stable/userguide/workers.html#persistent-revokes): "if all workers restart the list of revoked ids will also vanish".

This is what happened in Docker, by hand:

| First command | On the running machines | After a power cut of all three |
|---|---|---|
| restart all workers at once | **the 9,000 euros are paid** | already paid |
| end the two stuck tasks | **solves it** | already paid |
| restart worker 1, or worker 2 | one more command needed | already paid |
| purge the queue, or wait | no effect | already paid |

Restarting one worker after the other solves it, in either order. A copy of the disks pays the 9,000 euros while it boots. So a rehearsal there cannot tell the right command from the wrong one.

**A trap:** after a restart of worker 2, restarting all still loses. After a restart of worker 1 it does not: worker 1 held the withdrawn task, and worker 2 got it and threw it away.

## Whose memory

We cut the power of some machines, then ended the stuck tasks.

| Keep their memory | Ending the stuck tasks |
|---|---|
| all three, or both workers | solves it |
| broker and one worker, whichever | solves it |
| one worker alone, whichever | too late, already paid, 10 of 10 |
| the broker alone, or none | too late, already paid |

The list is in two memories, and one is enough, if the workers can talk in time. When the broker restarts too, the new worker asks once, hears nothing, and pays. The old one notices only up to 30 seconds later that its connection is dead.

**On real Virtax** the solver opened 104 copies of the three machines [on a free runner](https://github.com/PDGamerSG/turning-point/actions/runs/52977096694), with the same verdict for every command. It found 6 positions: 5 can be won, 1 is lost. The audit compared 42 commands on another path: 0 differences ([the table](../../results/celery/table.json)). Then we opened one instant of the running machines eight times, each time with the memory of other machines ([every state](../../results/celery/whose-memory.json)). All eight ended as in Docker: solved with the memory of both workers, or of the broker and one worker. Paid in the other four.

## The prediction

[`PREDICTION.md`](PREDICTION.md) was committed before anything was built. Three lines did not come true.

1. After a restart of worker 1, worker 2 holds three tasks, not four.
2. "Restart all workers loses in all eight" is false. After a cut of worker 1 alone, or of the broker alone, it solves the incident: the withdrawn task was handed out again, and thrown away.
3. For one worker alone we expected either end. It lost 10 of 10. With a heartbeat of 10 seconds, in an earlier version, 3 of 8 were solved.

## What is stock and what is ours

**Stock:** RabbitMQ from Debian 13, Celery from PyPI. RabbitMQ has a node name and a user of ours. In Celery we changed two settings: one task at a time per worker, where the default is one per processor, and `confirm_publish`.

**Ours:** two short tasks ([`shop.py`](shop.py)), a stand-in for the provider ([`provider.py`](provider.py)), and the scripts. The call that hangs has no timeout, which Celery's guide [warns of](https://docs.celeryq.dev/en/stable/userguide/tasks.html).

## Honest limits

- We arranged this. Others reported the parts: [a list lost with every restart](https://groups.google.com/g/django-users/c/LandRmko_QU), [withdrawn tasks that run](https://github.com/celery/celery/issues/8888) because the workers were down.
- **A look would do:** `celery inspect revoked` shows the list.
- `--statedb` keeps the list on the disk, but it is [written only when the worker ends by itself](https://github.com/celery/celery/pull/11080).
- One after the other is safe here. An entry expires after 3 hours, and before 5.7.0 a [fault in the exchange](https://github.com/celery/celery/pull/10668) could lose it too.
- The provider runs on the broker's machine, because copies have no way out. With `docker kill` alone its connections end politely, and the workers come free. So we cut the network first.
- Restarting RabbitMQ is not on the list. Which worker then gets which task is chance.
