# What is different in a whole copy

A whole copy has the memory, the processes and the disk of the original. It is still a machine of its own. Read on 31 December 2026, after a run of the [restic incident](../incidents/restic/README.md) gave an answer that did not fit.

| Property | In a copy | How we know |
|---|---|---|
| name of the machine | **new**. It is the name that Virtax gives the copy | [Virtax: fork](https://docs.virtax.dev/build/fork.md) |
| IP and hardware address | **new** | [Virtax: points](https://docs.virtax.dev/concepts/points) |
| wall clock | **set anew** at the start, so it jumps forward by the age of the point | the same |
| random numbers of the kernel | **new** since 0.1.27 | the same |
| random numbers inside a program | the same in every copy, so two copies can draw the same "random" value | [Virtax: fork](https://docs.virtax.dev/build/fork.md) |
| `/etc/machine-id`, names of disks | the same | the same |
| connections to the outside | still in memory, but nobody is at the other end. Our copies have no way out at all | the same; [`engine/virtax.py`](../turning_point/engine/virtax.py) |
| connections inside the machine, over 127.0.0.1 | they go on | not documented. We saw it: the open connection from Graphile Worker to its partner is there in a whole copy ([output](../results/looks/graphile-worker-live.json)) |
| process numbers | the same | not documented. We rely on it: sessions are ended by their number |
| boot id, uptime, monotonic clock | not known | not documented, and we did not look |

## Who reads one of these

We searched all scripts, state scripts and commands of our incidents.

- **The name of the machine:** only restic. It writes the name into each lock and compares it to decide whether the owner can still be alive.
- **Addresses:** everything talks over 127.0.0.1. Nobody reads the machine's own address.
- **The clock:** Graphile Worker asks whether a job is due (`run_at <= now()`), and gives up a lock after 4 hours. Redis has rules like "after 3,600 seconds if something changed", and Mosquitto saves every 30 minutes. Our copies are opened within minutes of their point. Somebody who opens a point hours later may see something else. We have not tried it.
- **Random numbers:** the etcd incident writes random filling. Its content does not matter.

## What the machines that were never copied prove about it

[55 machines](https://github.com/PDGamerSG/turning-point/actions/runs/52862958078) on 11 routes of the forgotten delete, Graphile Worker and etcd ended as the tables say. On these routes a new name, address and clock made no difference. They do not cover Redis, Mosquitto, the other PostgreSQL incidents, or a command that the tables call without effect. In our own kinds of problem whole copies ranked two rival commands as the machine that was never copied, [120 of 120](../results/README.md).

## Another difference, in the trials with an agent

There the machine stands still while the model thinks. That matters where something goes on by itself. In the [fourth trial](agents-with-a-gate.md) it did, and we changed the plan for it. We went back to the 22, 17 and 0 of 40 lost attempts of the third trial. In PostgreSQL everything waits for a lock and nothing moves by itself. In Mosquitto the warehouse needs about half a second to fetch what the broker has released, so an agent could look too early and send again. That did not happen: in 4 of the 22 losses without a gate the orders had been released before they were sent again, and in all four the agent gave no command in between. In the 17 and the 0 there is no such case. So standing still did not help or harm one of the arms there, as far as the records show.
