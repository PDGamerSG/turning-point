# What we expect

Written on 31 December 2026, before anything was built or started. We had read Celery's [guide](https://docs.celeryq.dev/en/stable/userguide/workers.html#persistent-revokes) and the source of version 5.7.0. No command below had been tried anywhere.

**The incident.** Three machines: RabbitMQ, and two machines with one Celery worker each. Support typed a refund of 9,000 euros in place of 90, withdrew it (`celery control revoke`), and sent the right one. Before any worker came to it, both workers got stuck: each waits for an answer of the payment provider that never comes, in a call without a timeout. Behind them wait three right refunds and the withdrawn one. A withdrawn task stays in the queue. The workers only remember, in memory, not to run it. A worker that starts asks the others for their list.

**Each command first, on whole copies of the three machines**

| Command | Expected |
|---|---|
| restart all workers at once | **lost**: both lists are gone, and the 9,000 euros are paid |
| restart worker 1 | nothing is paid yet, because worker 2 now holds all four tasks. Worker 1 has the list from worker 2. One more command is needed |
| restart worker 2 | the same, the other way round |
| end the two stuck tasks (`celery control terminate`) | **solves it**: the workers live on with their lists |
| purge the queue | no effect: the workers have already taken all four tasks, and purge does not reach those |
| wait | no effect |

One worker after the other also solves it, in either order.

**On copies of the three disks**

The 9,000 euros are paid while the machines boot, before the first command. So every command looks equally useless, also the right one. A copy of the disks is wrong here, but it does not recommend the wrong command. It recommends nothing.

**Whose memory**

We open the same instant eight times. Each time another set of machines keeps its memory, and the others start again from their disks. Then we end the two stuck tasks.

| Keep their memory | Expected |
|---|---|
| all three | solved |
| broker and one worker, whichever | solved: the other worker gets the list when it starts |
| both workers | solved: they connect again to the new broker, and still have their lists |
| one worker alone, whichever | either. The worker that starts asks once for the list. If the old one has not found the new broker by then, nobody answers |
| the broker alone | lost before the command |
| none | lost before the command |

In the failover incident both ends of a connection had to keep their memory. Here one of two copies of a list is enough, if the two can talk in time.

"Restart all workers at once" loses in all eight.

**Docker and a real power cut differ.** `docker kill` ends the connections of the machine politely. If the broker's machine is killed, on which the provider also runs, the stuck calls should fail and the workers come free by themselves. In a real power cut nobody tells them, and they should stay stuck. So in Docker we cut the network first, and then kill.
