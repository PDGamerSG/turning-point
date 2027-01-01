# Check your own runbook

You need [uv](https://docs.astral.sh/uv/), Docker, and about an hour for a first incident. A Virtax server is only needed for the last step, and a free GitHub runner can be that.

## 1. Copy the template

```sh
cp -r docs/template incidents/my-incident
```

Write `image = "my-incident"` into `incidents/my-incident/incident.toml`. Then:

```sh
docker build -t my-incident incidents/my-incident
uv run python -m turning_point.check incidents/my-incident/incident.toml --docker
```

The [template](template) is a small working incident: three letters have not gone out, and the worker still holds them in memory. The last command needs no Virtax. It tries the description in Docker and says what is wrong with it. Run it after every change. It removes its machines; to look inside one yourself: `docker run -d --name look --network none my-incident`, then `docker exec -it look sh`.

## 2. Make it yours

| File | What it must do |
|---|---|
| `Dockerfile` | Build a machine with your service and these scripts. Use an OCI image with `sh` and `timeout`, such as Alpine or Debian. The workflow builds it, and then uses it in place of `image` in the file. `ENTRYPOINT` and `CMD` are used as Docker would. Keep your data out of folders that the base image declares as `VOLUME`, or reset them: we have not tested how such a folder outlives a power cut everywhere |
| `main.sh` | Start everything at boot, **also after a power cut**. It is the first program and must not be your service: when the first program ends, the machine stops, and no command could restart the service. `/run` and `/tmp` are empty after a boot |
| `arm.sh` | Break it. If a step fails, the script must fail |
| `state.sh` | Print one JSON object with **all that can still matter**: what is stored, what waits, what has gone out. Leave out clocks, process numbers and random names, or no two copies will ever look equal. If your check remembers a number that a restart can give out again, such as that of a connection, show whether it is still to come, in use or past. The Docker check warns if eight tries of a command give eight new states. A longer migration may still finish. Cap a count ("2 or more") only if larger values make no difference to what can happen next. It must only look: if it has to change something to see it, it must put it back exactly. If you leave something out that does matter, different machines count as one, and a verdict can be wrong |
| `solved.sh` | Succeed only when the incident is solved: nothing lost, nothing done twice, nothing left waiting, and the service works. It may change the machine, because it only ever gets a copy. Exit code 0 means solved, any other means not solved. Four codes are no answer: 124 (out of time), 126 and 127 (something in it cannot run or is missing) and 137 (killed). Then it is asked again, and if that does not help, the state stays open |
| `incident.toml` | Name all of these, and list the commands of your runbook |

In `state`, the key `beyond_repair` with a text means: lost for this reason, do not go on from here. Use it only for what no command can take back. You can leave it out; then the solver finds out by trying.

For a group, a `passes` command without a machine name runs on every member.
All must succeed. A missing answer on one member takes priority over a failure
on another. A single script can branch on `$ROLE`. The [one writer check](../incidents/one-writer/passes.sh)
runs the usual checkout on the shop. On each running database it tries an insert
as the shop over a local socket and rolls it back. Only a read-only transaction
error counts as read-only. It accepts a stopped old primary after checking the
data directory, socket and local `pg_ctl status`.

## All entries of incident.toml

| Entry | Meaning | If left out |
|---|---|---|
| `name` | a short name | needed |
| `image` | the machine to start | needed, except with `--machine` |
| `moves` | the commands of the runbook, each a text or `{ say = "a name", run = "the command" }`. A command must not return before its work is done | needed |
| `state`, `passes` | see above | needed |
| `probe` | Extra checks that may write to the machine. Print one JSON object. The solver saves a clean point first, then runs this command in the room it discards. The answers count as part of the state under `probe`. This costs a save even on a match. The local Docker check skips it. The gate refuses a file that has it | none |
| `same_name` | `true`: a whole copy is called as its original was. Virtax gives every copy a new name. Set it if your software writes the machine's name down and compares it, as restic does ([why](what-a-copy-changes.md)) | `false` |
| `machines` | the incident spans several machines: `{ primary = { ROLE = "primary" }, app = { ROLE = "app" } }` starts one of each from the same image, with that environment, and they reach each other by these names. A command then says where it runs, as in `app: /opt/restart.sh`; without a name it runs on all of them, and so does `state`. Not with `--docker`. For a running group use [a patched Virtax](../virtax-patch/README.md#a-copied-network-keeps-its-addresses) with `--own-network --machine primary=ID --machine app=ID`. Each OCI image needs `sh` and `timeout`. Capture pauses the originals until all points are ready. Only `--compare` runs `state` on them. [An example](../incidents/failover/README.md) | one machine |
| `arm` | list of commands that break the machine, run in order, each must succeed | nothing is broken |
| `ready` | succeeds when the machine is up; asked again and again for 60 seconds, or for `settle_seconds` if that is longer. Ask the service itself, not whether a start script ran | it counts as up at once |
| `settled` | a command such as `/opt/idle.sh` that succeeds when work has stopped. We wait for it before reading `state`. Only its exit code matters. Use it when two equal readings could hide work in progress | wait for two equal readings |
| `user` | who gives the `moves`. `ready`, `arm`, `settled`, `state` and `passes` always run as root | `root` |
| `command_seconds` | the longest one command may take; then it is stopped | 20 |
| `quiet_seconds` | time between tries of `settled` or between looks at the state. Longer than any pause between two tries inside the machine | 0.5 |
| `settle_seconds` | how long we wait for `settled` to succeed or for the state to stop changing. Then it is an error | 20 |
| `wait_seconds` | also try doing nothing for so long, as one more command | not tried |

Every command runs with `sh -c`. Copies have no way out, so everything that belongs to the incident must be inside the machine, or in the machines of its group.

## 3. Get the verdicts

**On a GitHub runner, without a server.** Push the folder to your fork, open Actions, choose **incidents**, press **Run workflow** and give `incidents/my-incident/*.toml`. The verdicts are on the summary page. The workflow is strict: if any position could not be tried to the end, if the audit disagrees or could not be finished, or if there are more than 200 (`--max-positions`), it fails and says that there is no answer. Four to eight commands take 5 to 10 minutes, unless they wait for long.

**On your own Virtax.** `VIRTAX_API` is a bare address such as `10.0.0.5`, without `http://`. The workers must be able to pull the image; [`scripts/room-image.sh`](../scripts/room-image.sh) serves one from a Linux machine.

```sh
uv sync --extra virtax
uv run python -m turning_point.check incidents/my-incident/incident.toml               # a machine made from the image
uv run python -m turning_point.check incidents/my-incident/incident.toml --machine ID  # a running one of yours
```

What the verdicts mean, and what is done to a running machine of yours: [running-it.md](running-it.md#checking-a-runbook-of-yours).

## When not to use it

- **The fault is in a file or in the code.** A plain copy is cheaper and enough: [when is a copy of the disk enough?](when-is-a-disk-copy-enough.md)
- **The effect is outside the machine**, at a bank or a mail provider. Copies cannot reach it, so you would have to put a stand-in inside.
- **Many machines take part.** Every try needs a copy of each. We have done three machines.
- **You cannot say what matters.** Then the verdicts are guesses.

**How it fits with what teams do today.** [AWS](https://docs.aws.amazon.com/wellarchitected/latest/framework/ops05-bp01.html) asks for tested runbooks with an owner, and warns that they drift from the systems they describe. [Game days](https://oneuptime.com/blog/post/2026-08-06-on-call-runbook-game-day-validation/view) (August 2026) show whether a tired person can follow one: realistic alerts, bounded failures, somebody who watches. Tools such as [Gruntwork Runbooks](https://runbooks.gruntwork.io/authoring/testing/) run the steps and check their results, from a dry run to a real environment. None of these pages asks what a correct command does when it is given at the wrong moment, or whether the place of the rehearsal hides that moment. That question is all this tool adds. It needs somebody who can say what matters, and it replaces neither the practice nor the owner.

## Has a stranger managed it?

We let two test users try who knew nothing of the project. Both were automated agents, not people, so their speed says nothing about yours. We asked them to log every place where they had to guess.

**First, before this page existed.** The task was an incident of their own choice from the README alone. It ended with a working [Redis incident](../incidents/redis/README.md), solved on Virtax at the first attempt, but the verdict on us was: "Would I have given up? Yes, probably at the example file." They had to read the workflow, the source and another incident to go on. Their [log](../incidents/redis/STRANGER-LOG.md) names nine obstacles. This page, the template, `--docker`, a clear error in place of a hang of five minutes, and a repair for Alpine images come from it.

**Second, with this page, the template and `--docker`.** Again an incident of their own choice, from another service: [Mosquitto](../incidents/mosquitto/README.md), a message broker. A first version in 2 minutes, believed to work after 9. On Virtax it was solved at the first attempt, with every verdict as they had expected: a copy of the disk recommends sending the orders again, and that books them twice. "Would I have given up? No, not before the Docker check passed." No source of the solver and no other incident was opened. The next obstacle was named too: the check did not warn that a command which can be repeated for ever has no end of states, and that the workflow then gives no answer. It does now, and the first thing it caught was our own template. The [log](../incidents/mosquitto/STRANGER-LOG.md) has nine entries, and this page was changed for eight of them; the ninth asks for an earlier link in the README.

Two tries are no study. Nobody but us and these two has used it yet, as far as we know.
