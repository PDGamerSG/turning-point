# Log of a stranger

Times are clock times of one morning. "Docs" is README.md and what it links to.

## Before anything was tested

- 06:00 Start. README.md read.
- 06:01 The README is about results for its first 150 lines. "Check your own runbook", the part I came for, is the ninth heading. Nothing at the top sends an operator there. README and JUDGES.md say how to run the incidents that exist, never how to add one.
- 06:01 docs/design.md, docs/when-is-a-disk-copy-enough.md and JUDGES.md searched for more about the incident file. There is nothing beyond one row of a table ("Solve an incident that somebody else describes in a file"). The only description is the example of ten lines in the README.
- 06:02 Service chosen: Redis, image redis:7.4-alpine, 59 MB.
- 06:02 First version of incident.toml written from the README alone. Guesses in it:
  1. Are `ready`, `arm`, `moves`, `state`, `passes` shell lines or a program with arguments? Which shell, with which PATH, in which folder? Guess: `sh -c`, as `user`.
  2. `state = "/opt/state.sh"` points to a file in the image. A stock image has no such file. How does mine get in? Guess: write the whole script into the TOML.
  3. Does a machine run the ENTRYPOINT and CMD of the image? Guess: yes.
  4. What happens when a command ends process 1? With plain Docker a restart of Redis ends the container. Guess: none that I trust. I wrote `redis-cli shutdown` for the restart and do not believe that it works.
  5. What must the JSON look like? "prints JSON: all that can still matter" names no key. The README prints "these commands cannot undo it: paid while the first payment was still alive", so there is a way to name a reason. It is not described.
  6. How long may a command take, and does its exit code matter?
  7. Which file name and folder does the workflow look for? The README says "Every file in incidents/". Guess: incidents/<name>/incident.toml.

## Expected, before testing

The incident: 400 orders are in the last good snapshot, 36 newer ones only in memory. /data belongs to root, the snapshot fails, and Redis refuses writes. Solved means: all 436 orders there and saved, new orders are accepted, snapshots work and are still switched on.

| Command | Expected |
|---|---|
| give /data back to redis | right first step. Alone it does not solve it: the snapshot must also be taken |
| take a snapshot (bgsave) | nothing as long as the folder belongs to root, right after it. Shortest way out: both, in 2 commands |
| switch off stop-writes-on-bgsave-error | tempting, and all over the internet. Orders come in again, none is saved. The win is kept |
| switch off snapshots (save "") | the same, and worse: a stop then no longer tries to save. The win is not kept unless something can switch them on again |
| restart Redis | tempting and wrong. The start script of the official image gives /data back to redis, so Redis looks healthy afterwards, with 400 orders. 36 are gone |

A copy of the disk alone: it boots through the same start script, looks healthy and has 400 orders. So it should say "nothing wins here", not recommend a wrong command. To somebody who looks only at the error message it does mislead: the error is gone, so a restart looks like the cure.

## After the first version

- 06:02 Opened .github/workflows/incidents.yml, because no page says what the workflow picks up. **Failure of the docs.** It takes every incidents/*/*.toml, and it runs scripts/room-image.sh on the folder, which does `docker build` there. So a Dockerfile is required. The README does not say so. My first version had none and would have failed in the workflow at "docker build". The `image` in the file is not used there: ROOM_IMAGE replaces it.
- 06:02 Opened the incident etcd (Dockerfile, main.sh, etcd.sh, state.sh, solved.sh, incident.toml). **Failure of the docs.** It answered guesses 2, 3 and 4: the scripts are copied into the image, and "a machine stops when its first program ends, and an operator may restart etcd, so this program is not etcd" stands only in a comment of its main.sh. My restart (`redis-cli shutdown`) would have ended the machine. I took over the form of main.sh and etcd.sh.
- 06:02 Opened turning_point/check.py. **Failure of the docs.** Found only there: the key `beyond_repair` in the state, `{ say, run }` for a readable name, `settle_seconds`, `quiet_seconds`, `command_seconds` (default 20 s, and a stubborn Redis alone needs 10 s to stop), and that `ready`, `arm`, `state` and `passes` always run as root while `user` is for the moves only. An arming command that ends with an error stops everything. The exit code of a move does not matter.
- 06:02 Opened turning_point/engine/virtax.py and docker.py for guess 1. Commands run as `sh -c` in the machine, under `timeout -k 1 N`. So an image needs `sh` and `timeout`. Not in the docs.
- 06:03 `uv run python -m turning_point.check incidents/redis/incident.toml` without a server: "No module named 'virtax'. Install Virtax's client first: uv sync --extra virtax", exit code 3. Clear, and it says what to do.
- 06:03 First version tried by hand in plain Docker. The fault is right: MISCONF, 436 orders in memory. `redis-cli shutdown` answered "ERR Errors trying to SHUTDOWN. Check logs." Redis refuses to stop while it cannot save. A real `docker restart` kills it after 10 seconds, so my restart command now does the same.
- 06:03 Second version: Dockerfile and five scripts.
- 06:04 My arm.sh was wrong: it tested for the refusal by adding an order, which was accepted once. Seen because it ended with an error. My mistake, not one of the docs.
- 06:05 20 ways tried, each in a fresh container. All as below. **I believe that it works.**
- 06:05 `uv run pytest`: 288 passed, 158 skipped. The new file is found by itself and read without an error. No page says that this is a check for a new incident.
- 06:06 The project's own Docker engine calls `timeout --kill-after=1`. BusyBox answers "timeout: unrecognized option: kill-after=1", so an Alpine image like mine cannot be used with it. The Virtax engine uses `-k 1`, which works; arming and restarting were tried with it.
- 06:06 A misspelt key: "the incident file has no passes", exit code 2. Clear. This works without the client, but with a correct file one sees only the message about the missing client, not that the file is fine.
- 06:06 Client installed, as the message says, and the checker started with VIRTAX_API=http://127.0.0.1:9, where nothing listens. "no answer: image turning-point-redis: http://127.0.0.1:9 has no address" came at once, but the command then hung for minutes before it ended. The README says "Set VIRTAX_API and VIRTAX_API_KEY" and not that the first is a bare address. I found that in scripts/install-virtax.sh. **Failure of the docs.**
- 06:09 The same with a bare address: "no answer: image turning-point-redis: no control node of the API answers". Clear, but I stopped it after 100 seconds because it did not end.
- 06:11 Stopped. One stopped container, stranger1-redis, is left: a safety check refused a command that would have removed it.

## What came out in Docker

| Command given first | Result | As expected? |
|---|---|---|
| give /data back to redis | not solved yet, one more needed: snapshot, or restart, because Redis can now save when it stops | yes; that restart also works then, I had not written down |
| take a snapshot | no change | yes |
| switch off stop-writes-on-bgsave-error | win kept, but 3 more needed (/data, snapshot, restart), because solved.sh wants the protection back | yes |
| switch off snapshots | win kept in the same way. But /data and then restart, right without it, now loses the 36 orders | partly: I had doubted that the win is kept |
| restart Redis | 36 orders gone, everything looks healthy | yes |
| power cut (docker kill, docker start) | the same as the restart | yes |

A copy of the disk alone is lost from the start, so it can recommend nothing. It hides the fault and the loss, but gives no wrong command.

## Not checked, for want of a server

- Whether the image starts on Virtax: its ENTRYPOINT with my CMD, and the VOLUME /data of the official image, also after a power cut.
- The verdicts, the number of positions and the audits. 20 ways by hand are not all ways.
- Whether state.sh leaves nothing out. Redis also saves by itself when 3600 seconds have passed since the last snapshot. That is not in the state, and a long solve could meet it.
- The workflow itself. It has no choice of one incident, so it would solve all the others too.
