# Running it

**Without a server, about five minutes.** Fork this repository, open Actions, allow workflows, choose **try** and press **Run workflow**. It needs no keys. Two free GitHub runners each install Virtax and build the room. One solves an incident whose work is still alive, the other one whose work is dead. Each then arms a fresh machine, checks that it is at the start position, and runs in separate copies the command that files-only copies recommend and the one the table recommends. The result is a table on the run's summary page ([an example](https://github.com/PDGamerSG/turning-point/actions/runs/52838545579)).

**The incidents in public software, the same way.** Choose **incidents** and press **Run workflow**. Every file in [`incidents/`](../incidents) except restic, which has no trusted map yet, and those in `others/` is solved on a runner of its own, in about five minutes each (Graphile Worker needs about 35, because its wait takes 100 seconds, Celery 15 and the failover eight), and its verdicts are on the run's summary page.

**The incidents that others wrote.** Choose **others** and press **Run workflow**. Each machine holds Docker and the authors' whole lab. The box **whole** runs the big one with all its commands, which had no answer so far. [What they are](../incidents/others/README.md). **course** runs the 26 labs of a whole course, each on a runner of its own. [What came out](../incidents/others/COURSE.md).

**On your own Virtax.** Set `VIRTAX_API` (a bare address such as `10.0.0.5`, without `http://`) and `VIRTAX_API_KEY`. The room is an OCI image that your workers must be able to pull. [`scripts/room-image.sh`](../scripts/room-image.sh) builds it and serves it from a registry on a Linux machine with Docker:

```sh
uv sync --extra virtax
export GITHUB_ENV=$PWD/.env.room            # the script writes ROOM_IMAGE, ROOM_USER and ROOM_TOKEN there
./scripts/room-image.sh
set -a; . ./.env.room; set +a

uv run python -m turning_point.play --family export_job --seed 1 --out runs/play
uv run python -m turning_point.play --table runs/play/export_job-1.json --at 0 --then @files --then @best
uv run python -m turning_point.play --table runs/play/export_job-1.json --at 3 --then "svc status"
```

`--at N` arms a fresh machine, walks to position N by the shortest known commands, and compares the state's fingerprint after every step. Each `--then` runs in its own whole copy and shows before, after, the table's verdict and a fresh grade. The exit code is 1 if a machine did not do what the table says.

**Tests**, without Virtax: `uv run pytest`. With Docker, the room itself: `docker build -t turning-point-ops rooms/ops && uv run pytest -m docker`.

How it is built, and the rules of the comparison: [docs/design.md](design.md).

## Checking a runbook of yours

Proven on real Virtax in [this run](https://github.com/PDGamerSG/turning-point/actions/runs/52838754523), with the owner's side played by [`scripts/prove_check.py`](../scripts/prove_check.py). A machine with an open network holds a half-done payment in the memory of a process:

```
half-paid: 4 positions, 34 machines
  SAFE      bash /srv/finish     solves it
  DANGER    bash /srv/pay-again  these commands cannot undo it: paid while the first payment was still alive
  NO EFFECT bash /srv/call-out   changes nothing that the state shows
Shortest way out: bash /srv/finish
```

`call-out` opens a connection to the internet. It works in the owner's machine and in none of the copies. Afterwards the machine was as before, nothing was left in the cluster, and the half-done payment still finished in it. That incident is a small one of our own on a stock Debian image.

**[Step by step, with a template and all entries of the file](your-own-incident.md).** In short: `turning_point/check.py` solves an incident of yours and says which commands of your runbook are safe right now. You describe the incident in a file:

```toml
name = "stuck-queue"
image = "docker.io/library/debian:trixie-slim"  # not needed with --machine
user = "root"                                   # who gives the commands
ready = "test -e /run/ready"                    # succeeds when the machine is up
arm = ["..."]                                   # breaks it; not needed with --machine
moves = ["queue flush", "systemctl restart worker"]
state = "/opt/state.sh"                         # prints JSON: all that can still matter
passes = "/opt/solved.sh"                       # succeeds when the incident is solved
wait_seconds = 60                               # optional: also try doing nothing for a minute
```

```sh
uv run python -m turning_point.check incident.toml --docker        # only: is the file sound? Needs no Virtax
uv run python -m turning_point.check incident.toml                 # a broken machine made from the file
uv run python -m turning_point.check incident.toml --machine ID    # a running machine of yours, as it is now
```

For each command it prints `SAFE`, `WIN KEPT`, `NO EFFECT`, `DANGER` (a win was possible before it and is not after it) or `UNKNOWN`, with the reason, and then the shortest way out. The answer is as good as your `state` command: if that leaves something out, different machines count as one. The audits can show this, but only on samples.

**What it does to your machine.** Runbook commands run only in copies. Each machine needs an OCI image with a shell (`sh`) and `timeout`. Virtax holds a single machine still for the instant of capture. For a group, the check pauses all originals until every capture is ready. This can take longer on busy machines. If you see `STILL PAUSED`, run `vx machine resume ID` for each ID listed. Only `--compare` runs your `state` command on the originals. It reads at least twice, until two readings agree, and refuses to answer if a first copy differs.

Every copy of your machine gets its network devices on a private network of its own, with no way out. A command that pays or mails somebody reaches nobody. For the same reason a command that needs an outside service fails in the copies.

| Exit code | Meaning |
|---|---|
| 0 | no command is a `DANGER` right now (some may be `UNKNOWN`) |
| 1 | at least one command is |
| 2 | no answer: a mistake in the file, a failure, or an audit that could not be run or found the `state` command incomplete |
| 3 | Virtax's client is not installed: `uv sync --extra virtax` |

`--table FILE` saves the whole table, and `turning_point.play --table FILE` prints it as a map.
