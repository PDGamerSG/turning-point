# A stranger's log: an incident for Mosquitto

The log of an automated tester who knew nothing of the project. Clock times are local, on 31 December 2026.
"FAILURE" marks a place where the documentation was not enough and I had to look at source code or another incident.

- **06:15** Start. README.md first. It is long. The line for me ("An operator? Check your own runbook") is at line 21, after two screens, and it is the right link.
- **06:16** Read docs/your-own-incident.md, all files of docs/template, and docs/when-is-a-disk-copy-enough.md.
- **06:17** Unclear: section 1 says to build `my-incident` and then "write image = ..." into the file as a comment after the build line. The run line follows at once. Whoever pastes the block runs the template with the image name `turning-point-letters`, which they have not built.
- **06:17** Guess: is `arm.sh` and `solved.sh` allowed to change the machine? The README says that grading happens in a throwaway copy, so `solved.sh` may send a test order. The guide does not say so, and it says nothing about `state.sh`: may that one have a side effect? Mosquitto does not tell what waits for a client. The only way I know is to let it write its memory to the disk, read the file, and put the old file back.
- **06:17** Silent: the official image has an `ENTRYPOINT` and declares two folders as `VOLUME`. The guide says nothing about either. Is a volume part of "the disk" that a power cut keeps? I avoid both: `ENTRYPOINT []`, and my own folder.
- **06:17** Silent: "send the orders again" can be given any number of times, so there is no end to the states. The guide does not say what the solver does then.

## What I expect, before any test

The warehouse got a new password. It is in the broker's file, but the broker still has the old one in memory, so it refuses the warehouse and keeps three orders for it. Persistence is on; the broker writes to the disk when it is stopped politely, and otherwise every 30 minutes.

| Command | I expect |
|---|---|
| reload the broker | right: it reads the password file, the warehouse gets three orders |
| restart the broker | right too: it saves what waits, and reads the new file at the start |
| restart the warehouse | no effect |
| send tonight's orders again | tempting, because nothing has arrived. Wrong: every order then waits twice and is booked twice |
| let the broker save to disk | solves nothing, but after it a power cut no longer loses the orders |

**A copy of the disk alone would mislead.** Its broker starts with the new password and knows of no order. There "send tonight's orders again" solves it, and reload and restart do nothing. On the live machine exactly that command loses.
- **06:17** First version of all files is written, nothing tested yet.
- **06:17** First check, 10 seconds. Error: "`arm`: '/incident/arm.sh' failed (1): Warning: File /data/broker/passwords owner is not root. (...) Error: Connection refused". The step and the output were right and pointed me at the broker, but the cause was one step earlier: the broker had never started, and my `ready` succeeded all the same ("The machine starts and becomes ready"). My mistake. The guide could say that `ready` has to test the service, not that the script has run.
- **06:18** To find the cause I needed a look inside. The guide offers none: the check removes its container, and no page says how to start the machine by hand and look around. I started one with `docker run`: "Unable to write pid file". Removed that entry; `ready` now waits for a broker that answers.
- **06:19** Second check, 50 seconds: "The description is sound as far as Docker can tell." Four of five commands do what I expected, and it says by itself that a copy of the disk alone would mislead. That is the most useful line of the whole tool.
- **06:19** But it says "let the broker save to disk: changes nothing", and I expected `waiting_on_disk` to change. The check gives no hint, since it cannot know. By hand, with a third of a second in between, it does change. The likely cause is mine: the signal only starts the saving, the check looks at once, and my `state.sh` takes the new file for its own and removes it. The guide warns of clocks and random names in `state.sh`, but not of a `state.sh` that changes the machine it looks at, and not of commands that return before their work is done.
- **06:19** "CHECK `passes` fails on the healthy machine too. Right only if work is still to be done." Correct here: on the healthy machine the orders are not sent yet. The line told me what to think about.
- **06:20** Third check, 66 seconds, after giving "save to disk" half a second to finish: all five commands and the power cut do what I expected.
- **06:20** Unclear, and not named by the check: "send the orders again" can be repeated for ever, and each time the state is new. The guide is silent. docs/design.md says that a position which can lead to an open one is open too, so I expect UNKNOWN for exactly the dangerous command. `--help` has `--max-positions`, without a word on its default or on what happens there.
- **06:21** FAILURE: looked into .github/workflows/incidents.yml, to see what it needs from my folder. It runs the check with `--strict`: "no answer (exit code 2) if anything stayed open". So my first version would probably have ended without an answer after a long run. Neither the guide nor the README says that the workflow is strict.
- **06:21** Way out, my own idea: `state.sh` says "1+" for order 1 twice or more. A third time makes nothing worse, and the states have an end. By hand: sent once and sent twice now look equal, and a reload or a restart afterwards books every order twice.
- **06:22** By hand, with `docker kill` and `docker start`: after "save to disk" and a power cut the orders are booked once. After a second power cut they are booked twice, because the saved file still holds them.
- **06:23** `quiet_seconds`: the warehouse tries again every half second, exactly the default. Two looks could both fall before its next try. I set 2. The table of entries explains it well enough, but nothing says how to choose it: longer than the longest pause of any retry in the machine.
- **06:24** Fifth and last check, 75 seconds: same result, exit code 0. `uv run pytest`: 301 passed, 158 skipped. **I believe it works.**
- **06:24** By hand: the same second booking comes after "restart the broker" and a power cut. I had not expected that. The restart solves the incident, but until the next save the disk still holds the orders. The check says only "solves it" for the restart and hides that `waiting_on_disk` changed as well.

## What I could not check

- The verdicts. The check with Docker tries single commands, no sequences. That "send tonight's orders again" is a DANGER and not only a change, I know from my hand tests of two commands in a row, not from the tool.
- Whether the machine boots from this image on Virtax without its entrypoint, and whether saving and copying the running broker keeps it well.
- How many positions there are, how long a run takes, and whether the workflow finds the folder. By its pattern `incidents/*/*.toml` it should.
- Whether my `state.sh`, which writes a file and puts the old one back, disturbs the solver.

I did not run the unchanged template, and I did not open another incident or the source of the solver.
