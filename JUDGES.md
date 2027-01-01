# For judges

**Website:** [turning-point.pallabdas.me](https://turning-point.pallabdas.me) shows the idea in one minute.

**In one sentence:** Turning Point maps a live incident in whole Virtax copies, every listed command from every state they lead to, and shows where a rehearsal without the memory recommends the command that loses. It never acts on the original machine.

## Two minutes, nothing to install

1. Clone the repository and open [`docs/view.html`](docs/view.html) in a browser. It is one file and needs no server. It replays recorded results: each state in it comes from a real machine, but no machine runs while you click.
2. Press **Do what the disk copy recommends**. The same command goes to both copies of one instant of a stock PostgreSQL. The copy of the disk is solved. On the machine that kept its memory, a forgotten `delete` runs, and 0 of 436 orders are left.
3. Choose **PostgreSQL: a forgotten delete, already gone** and press it again. Now both are solved. Whether the advice is right depends on what was in memory. **etcd: out of space** is the opposite case: there a copy of the disk was enough in all 13 states of that one incident.

## If you build Virtax, read these first

1. **A copied network inside Virtax 0.1.28**: [the patch](virtax-patch/README.md#a-copied-network-keeps-its-addresses), about 200 lines of Rust. Your packet programs already look for a machine by scope and address, so two scopes may have the same addresses. Only the cluster's rules asked for a real fabric around them. The patch adds rules 16 for a scope that is connected to nothing. Copies of running machines then keep addresses, names and open connections, beside the original, with nothing put into them. On a free runner 40 copies of three machines, all with the same addresses, compared 4.7 million messages at both ends: 0 faults ([run](https://github.com/PDGamerSG/turning-point/actions/runs/53032026219)). Virtax's own tests of the three changed packages, 3,064 of them, pass with it in [the workflow](.github/workflows/patch.yml), those that load the packet programs too. What it costs, and what we did not try, is on the page.
   **It uncovered a fault in Virtax 0.1.28 itself.** In its first second a connected network can lose a machine's question for a name, because `udev` overwrites the hardware address of the device that answers. Packet captures show it in all 9 of 9 cases among 8,053 copies. With the fix: 0 of 8,314. By the code it concerns every connected network, but we saw it only on a build with our patch. [Reported](https://github.com/boxd-sh/virtax/issues/3270).
2. **Three machines captured at one instant**, with the TCP connections between them open in every copy: [`group.py`](turning_point/engine/group.py). [The proof](scripts/prove_group.py) gives every message a random token, because TCP would hide a wrong capture. 0 faults in 120 busy connections; [the control](results/failover/careless.txt), captured without the pause, has 147.
3. **Whose memory decides.** One instant of a PostgreSQL failover, opened with every mixture of memory and disk. Orders are lost only if two of the three machines keep their memory, because the danger is the connection between them. [All eight were predicted](incidents/failover/README.md). In a [second incident](incidents/celery/README.md), with Celery, one of two workers' memories is enough, but only together with the broker's.
4. **A smaller patch**, off by default: [a copy keeps the clock of its point](virtax-patch/README.md). Our own audit refused a result, and the reason was the clock: it jumps by the age of the point, and PostgreSQL then ends a replication connection that was never silent. With the patch, copies of a 90 and a 180 second old point keep it. And a live backup in a 24 minute old copy finishes, where the default clock makes it give up ([run](https://github.com/PDGamerSG/turning-point/actions/runs/52969519004)).

## Ten minutes

```sh
git clone https://github.com/PDGamerSG/turning-point && cd turning-point
uv run python -m turning_point.play --table results/incidents/postgres-queue-live.json    # the whole map of that PostgreSQL incident
uv run python -m turning_point.paper results/tables       # a second model checks every move of our own 14 incidents
uv run python scripts/published_numbers.py                # the numbers in docs/evidence.md, and the cost
uv run pytest -q                                          # no Virtax needed
```

The tests should end with no failure. Many are skipped, more than 150: they need Docker and the images of the incidents. Three more need Virtax's client or the training packages.

These commands need only [uv](https://docs.astral.sh/uv/). On real Virtax, with no server of your own: fork, open **Actions**, allow workflows, choose **try**, press **Run workflow** (about five minutes). It solves a payout incident of our own, not the PostgreSQL one: once with the work alive and once with it dead. It then runs the advice of the disk copy and that of the table on fresh machines. **group** repeats points 2 and 3 above in a few minutes. **incidents** solves the incidents in software that is not ours: PostgreSQL, Graphile Worker, etcd, Redis and Mosquitto. It leaves out restic, which has no clean answer on Virtax yet (Graphile Worker needs about 35 minutes, the others about five).

Where to look in the code: [`engine/virtax.py`](turning_point/engine/virtax.py) for every Virtax call, [`engine/group.py`](turning_point/engine/group.py) for several machines, [`solve.py`](turning_point/solve.py) for the solver and its audits, [`check.py`](turning_point/check.py) to use it on a machine of your own.

## What holds, and where to check it

| Claim | Evidence |
|---|---|
| Acting in a whole copy has the same result as on a machine that was never copied, 120 of 120. In a copy of the disk alone it has in 70 of 120, and in 0 of 40 where the work is alive. What we counted: does it solve the problem, yes or no, for each of two rival ways to act in 60 problems | [labels](results/README.md), [run](https://github.com/PDGamerSG/turning-point/actions/runs/52769143045) |
| Incidents are solved to the end: of 521 states 407 are won and 110 proven lost. 4 were left open on purpose | [tables](results/tables), runs [1](https://github.com/PDGamerSG/turning-point/actions/runs/52848155595) and [2](https://github.com/PDGamerSG/turning-point/actions/runs/52849841158) |
| In software that is not ours, the command a disk copy recommends can lose everything, as we predicted (by our own commit times, before we built it) | [forgotten delete](https://github.com/PDGamerSG/turning-point/actions/runs/52860515954), [Graphile Worker](https://github.com/PDGamerSG/turning-point/actions/runs/52856367054), and [etcd](https://github.com/PDGamerSG/turning-point/actions/runs/52860182765), where it is right. Also [Mosquitto](https://github.com/PDGamerSG/turning-point/actions/runs/52874733019), by a test user, an AI agent. [55 of 55 machines that were never copied](https://github.com/PDGamerSG/turning-point/actions/runs/52862958078) ended the same way |
| Merging equal states is right as far as we looked: 0 differences in where commands lead, power cuts included. These audits did not compare [the grade](docs/evidence.md#the-incidents-of-our-own) | the audits in runs [1](https://github.com/PDGamerSG/turning-point/actions/runs/52848155595) and [2](https://github.com/PDGamerSG/turning-point/actions/runs/52849841158), and [the same moves worked out on paper](turning_point/paper.py) |
| A runbook can be checked against a running machine that is only captured, with copies that reach nobody | [`prove_check.py`](scripts/prove_check.py), [run](https://github.com/PDGamerSG/turning-point/actions/runs/52838754523) |
| In our own incidents the same command from the same moment always ended in the same state, 0 of 13,440 copies differed. In Graphile Worker we saw one race ([limits](docs/limits.md)). Copies of copies hold down to 72 levels | [results/depth.md](results/depth.md) |
| A small model taught by whole copies passed 152 of 168 exam problems, the same model taught by copies of the disk 102, untrained 52. The plan, the wording of each outcome and the weak points were written before any score was opened | [the exam](docs/evidence.md#the-exam), [run](https://github.com/PDGamerSG/turning-point/actions/runs/52914676284), [every answer](results/exam) |
| 96 incidents cost 75,132 machines and 13.4 hours of free runner time | [cost](docs/cost.md) |
| Behind a silent gate that rehearses in disk copies, a small untrained model lost 17 of 40 attempts, behind the same gate with whole copies 0 of 40, but there 16 stayed unsolved. Without a gate it lost 22 of 40. In the comparison we had planned, where the gate also spoke, disk copies lost 28 of 40, whole copies 0. Two arranged incidents, one model | [the trials and every conversation](docs/agents-with-a-gate.md) |

**If you build Virtax:** [what we learned about it](docs/how-it-uses-virtax.md#what-we-learned-about-virtax), 72 levels of copies, 13,440 repeats, and one thing we cannot explain.

## What does not hold, or is not known

[Ten hard questions, with short answers](docs/hard-questions.md), and:

- **The gate for agents is not always a help.** On a third machine, Graphile Worker, nobody lost anything without it when the commands came within a second, and with it the agent solved fewer, 12 against 19 of 20. With five seconds between the commands it paid twice in 20 of 20 attempts without the gate and in none with it; that part was planned after we had seen test attempts ([trial](docs/agents-with-a-gate.md)).
- **In a stranger's whole course a disk copy never advised a loss.** We ran [all 26 Linux labs of one course](incidents/others/COURSE.md) with four choices each: the authors' fix, a restart of the services, a restart of the server, and a wait. 22 got a clean answer. Our own audit refused the other four, 02, 04, 05 and 17, and we do not count them. A restart of the server solved none of the 22 and lost for good in 6. In 16 a disk copy advised that restart first, a detour, and in the 6 where the restart loses it advised nothing. Of 66 predictions written before the first run 65 were right, but 32 of them were the easy "no effect". These labs are not in the counts of 25 or 414 on our pages.
- **A whole copy misled us once.** It has a new name, and restic decides by the name. The copy of the disk was right there ([what differs in a copy](docs/what-a-copy-changes.md)).
- **A careful look at the live machine mostly shows the danger.** In five of our seven live incidents in public software one standard command does, in two there is only a hint ([table, with every output](docs/would-a-look-do.md)). With only the first commands that public pages name it is shown in 3, hinted at in 2 and not shown in 2 ([table](docs/first-three-commands.md)). etcd is not among the seven: nothing is at risk in its memory. We graded this ourselves and knew the answers. In the forgotten delete, the small model with a readable list and no gate lost 1 of 20. The tool earns its cost where a rehearsal is going to happen anyway: on a copy of the disk it can pass and be wrong, because there the sign is gone.

- We or our test users, AI agents, arranged all incidents but four. [Three were written by strangers](incidents/others/README.md), with their fault, check and solution unchanged, and predicted before the first run. restic is rebuilt from a user's report. The software in 11 of them is stock, the scripts and checks around them are ours. They show mistakes of an operator, not faults of that software.
- "Lost" holds for the listed commands and for what we record of a machine. The audits are samples.
- Files-only advice never lost where no unfinished work was in memory, over 414 positions of our published incidents: [the rule, and where it fails](docs/when-is-a-disk-copy-enough.md). At the start it is right in all 8 incidents whose work is already dead, and when the fault is in a file. After some commands new work can be in memory there too, and then it can lose: in 4 later positions of `sign_off` and Graphile Worker. Until 31 December we had counted 4 more, in `held_lock`. There we had left the next state open, and it can still be won ([correction](docs/evidence.md#correction-of-31-december-2026)).
- **The gain in training did not carry over to new kinds of problem.** In the three kinds that no student had practised it is 57 against 54 of 72, no clear difference. The students' lessons differ most in `held_lock`; without it the result is 129 against 102 of 144. A rule that never looks and only reacts to a refusal passes 144 of 168; 152 is not clearly better (13 to 5, p = 0.10). Trained again from another start, the gap repeats, 144 against 91, but that student only equals the rule ([the repeat](docs/follow-up.md#3-does-the-result-repeat)).
