# Limits

**A whole copy is not the same machine where software checks who it is.** Virtax gives every copy a new name. In one incident, restic, that misled us: the whole copy said that the documented `unlock` changes nothing, and on the original it solves the incident. The copy of the disk was right. Our audit did not notice, because it compares copies with copies. We searched all other incidents: none reads the machine's name. The clock of a copy jumps forward by the age of its point, and in the same incident that made a running backup give up. [What is different in a copy](what-a-copy-changes.md).

**What "proven lost" means here.** None of the listed commands, in any order and number, leads to a machine that passes. It holds for those commands, for positions that we did not leave open, and for machines at rest: we wait until nothing goes on by itself, and a machine that would heal later is not seen. It also rests on our description of the state and on our rules for what is beyond repair. Both are tested on real machines, not proven.

**What we claim.** On incidents we arranged ourselves, for people and agents that act on running services, choosing commands by plain copies of the disk can recommend exactly the command that loses: doing live work a second time, or setting something free that only waits in memory. This is not a claim about agent training in general, and not about systems that stop their services politely before they save the files (see [follow-up question 2](follow-up.md)).

## In detail

- "Proven" has the limits given above: the listed commands, positions not left open, machines at rest, and our description of the state. The audits are samples. They can find a mistake, not rule one out.
- We assume that a command does the same thing each time from the same state. In our own incidents 0 of 13,440 repeated copies ended otherwise ([results/depth.md](../results/depth.md)), as far as our description of the state shows. A race in another service breaks that, and we have seen one: in [one repeat](https://github.com/PDGamerSG/turning-point/actions/runs/52866659475) of the live Graphile Worker incident, the 100 seconds of "wait" ended just before the partner had finished its orders. That gave 31 positions in place of 30. It happened where the incident was already lost, and no verdict changed. The other 17 of 18 repeated tables are the same as the published ones.
- We wrote the incidents. One, [restic](../incidents/restic/README.md), follows a user's report, with differences that its page lists. For the others the mechanisms are documented in public post-mortems, the exact incidents are ours, and for `sign_off` we found no report with its mechanism: [docs/real-incidents.md](real-incidents.md).
- The state of our incidents is small enough to read in one command. A real system needs its own reader and its own list of commands.
- Some positions are left open on purpose, for example when more and more runs wait in one line.
- Files-only advice is not always wrong. If the work is already dead, both kinds of copy agree at the start. After some commands new work can be in memory, and then they can part again. For a pure code bug, saving files is enough.
- If services are stopped politely before the copy, two of our kinds of problem do not give the wrong advice at all: the stop itself finishes the work ([follow-up question 2](follow-up.md)).
- A files-only copy boots again, and that also starts services somebody had stopped. Such a copy can look solved when the original machine still needs a start command. We count these cases apart ("too early") and not as lost.
- The exam has one model and one training run per arm. Its gain did not carry over to kinds of problem that the students had not practised: 57 against 54 of 72.
