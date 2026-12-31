"""Write the starting point for an incident of your own. All that is the same in every incident is done.

    python -m turning_point.new incidents/my-case --image redis:7.4-alpine \\
        --start "docker-entrypoint.sh redis-server" --ready "redis-cli ping | grep -q PONG"

Four places are left, marked FILL_IN 1 to 4: what can still matter, what solved means, how to break it, and
the commands of the runbook. Until a place is filled in, the check stops there and names it.
"""

from __future__ import annotations

import argparse
import re
import shlex
import sys
from pathlib import Path

DOCKERFILE = """\
FROM @IMAGE@
# main.sh gives the image's own start command itself, so that it can also restart the service.
COPY main.sh /incident/
USER root
RUN chmod 755 /incident/main.sh && sh -n /incident/main.sh && command -v timeout && command -v setsid \\
    || { echo "main.sh has a mistake, or the image has no timeout or setsid"; exit 1; }
ENTRYPOINT []
CMD ["/incident/main.sh"]
"""

MAIN = r"""#!/bin/sh
# Fill in 1 to 3: write your lines in place of the FILL_IN line. Build the image again after every change.

# All that can still matter: what is stored, what waits, what has gone out. One line for each:
#     fact NAME 'COMMAND' [MOST]        for example: fact orders 'redis-cli llen orders' 3
# With MOST, a larger number shows as "more than 3". Set it for every number that a repeated command raises,
# or there is no end of new states. No clocks, process numbers or random names. A fact only looks: it must
# change nothing in the machine.
state() {
    FILL_IN 1 in main.sh: what can still matter
}

# What solved means: nothing lost, nothing done twice, nothing left waiting. Every line must succeed (one that
# begins with ! is not looked at). That the service answers is tested before. This may change the machine.
solved() {
    FILL_IN 2 in main.sh: what solved means
}

# How to break the healthy machine. Every line must succeed. Wait until the harm is done, and test that it is.
arm() {
    FILL_IN 3 in main.sh: how to break it
}

# Asks the service itself. `restart` waits for this too.
answers() {
    @READY@
}

signal=TERM  # what `docker stop` sends to your image; for postgres it is INT

# From here on nothing has to be changed.
log=/var/log/service.log
running() { [ -d "/proc/$1" ] && ! grep -q '^State:.Z' "/proc/$1/status"; }
pid() { cat /run/service.pid 2> /dev/null || echo none; }
ready() {
    running "$(pid)" || { tail -n 10 $log; echo "the start command has ended; it must stay"; return 1; }
    answers || { tail -n 10 $log; echo "the service does not answer"; return 1; }
}
start() {
    running "$(pid)" && return
    cd "$(cat /run/service.folder)" || return 1
    setsid "$0" serve >> $log 2>&1 < /dev/null &
    echo $! > /run/service.pid
    for _ in $(seq 100); do ready > /dev/null 2>&1 && return; sleep 0.2; done
    ready
}
stop() {  # as `docker stop` does it: ask, and kill after 10 seconds
    old=$(pid)
    running "$old" || return 0
    kill -s $signal "$old"
    for _ in $(seq 100); do running "$old" || return 0; sleep 0.1; done
    kill -s KILL "$old"
    while running "$old"; do sleep 0.1; done
}
fact() {
    value=$(timeout 5 sh -c "$2" 2> /dev/null)
    code=$?
    value=$(printf %s "$value" | tr '\n\t' '  ' | tr -d '\000-\037')
    case $code in 126 | 127) echo "fact $1: a command was not found: $2"; exit 99 ;; esac
    [ $code = 0 ] || [ -n "$value" ] || [ "$1" = beyond_repair ] || value="no answer"
    [ -n "$3" ] && [ "$value" -gt "$3" ] 2> /dev/null && value="more than $3"
    printf ', "%s": "%s"' "$1" "$(printf %s "$value" | sed 's/["\\]/\\&/g')"
}
filled_in() { ! grep -o "FILL_IN [$1] .*" "$0" | head -n 1 | grep .; }
case ${1:-boot} in
    boot)  # the first program: when it ends, the machine stops, so it is not the service
        pwd > /run/service.folder
        start
        while :; do sleep 3600 & wait $!; done ;;
    serve) exec @START@ ;;
    ready | start | stop) "$1" ;;
    restart) stop; start ;;
    arm) filled_in 123 || exit 1; set -e; arm ;;
    solved) filled_in 12 || exit 1; set -e; ready; solved ;;
    state)
        filled_in 12 || exit 1
        facts=$(fact service "$0 ready > /dev/null && echo answers"; state)
        [ $? != 99 ] || { printf '%s\n' "$facts" | sed 's/.*fact /fact /'; exit 1; }
        printf '{%s}\n' "${facts#, }" ;;
    *) echo "main.sh start | stop | restart | ready | arm | state | solved"; exit 2 ;;
esac
"""

INCIDENT = """\
# What is broken, and what must not get lost? Write it here in a sentence or two.
name = "@NAME@"
image = "@NAME@"          # docker build -t @NAME@ @FOLDER@

ready = "/incident/main.sh ready"
arm = ["/incident/main.sh arm"]
state = "/incident/main.sh state"
passes = "/incident/main.sh solved"
command_seconds = 40     # a restart may take 10 seconds to stop and 20 to start
quiet_seconds = 1        # longer than any pause between two tries inside the machine

# The commands of your runbook, also the tempting ones. A command must not return before its work is done: if
# it only starts something, wait for its end, or add `; sleep 1`. Take the restart out if nobody would do it.
moves = [
    { say = "restart the service", run = "/incident/main.sh restart" },
    { say = "FILL_IN 4", run = "echo 'FILL_IN 4 in incident.toml: the commands of your runbook'; exit 127" },
]
"""


def files(folder: Path, image: str, start: str, ready: str) -> dict[str, str]:
    """The content of every file, or a ValueError that says what is wrong with what was given."""
    if ".." in folder.parts or not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", folder.name):
        raise ValueError(f"{folder}: the folder's name may hold small letters, digits and single dashes only")
    if not re.fullmatch(r"[A-Za-z0-9][\w./:@-]*", image, re.ASCII):
        raise ValueError(f"--image: {image!r} is not the name of an image")
    for option, command in (("--start", start), ("--ready", ready)):
        try:
            words = shlex.split(command)
        except ValueError as error:
            raise ValueError(f"{option}: {error}") from error
        if not words or not command.isprintable():
            raise ValueError(f"{option} must be a command in one line")
    parts = shlex.shlex(start, posix=True, punctuation_chars=True)
    parts.whitespace_split, parts.commenters = True, ""
    if any(set(part) <= set("();<>|&") for part in parts):
        raise ValueError('--start must be one program with its arguments; for more: sh -c "..."')
    if re.match(r"\s*\w+=", start):
        start = f"env {start}"
    blanks = {"IMAGE": image, "START": start, "READY": ready, "NAME": folder.name, "FOLDER": str(folder)}
    return {
        name: re.sub("@([A-Z]+)@", lambda blank: blanks[blank[1]], text)
        for name, text in (("Dockerfile", DOCKERFILE), ("main.sh", MAIN), ("incident.toml", INCIDENT))
    }


def main() -> int:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("folder", type=Path, help="a new folder, for example incidents/my-case")
    ask.add_argument("--image", required=True, help="the image of your service, for example redis:7.4-alpine")
    ask.add_argument(
        "--start", required=True, help="its ENTRYPOINT and CMD in one line; it must stay in the foreground"
    )
    ask.add_argument(
        "--ready", required=True, help="succeeds when the service answers: 'redis-cli ping | grep -q PONG'"
    )
    given = ask.parse_args()
    try:
        texts = files(given.folder, given.image, given.start, given.ready)
        given.folder.mkdir()
    except FileExistsError:
        print(f"{given.folder} exists already, nothing was written", file=sys.stderr)
        return 2
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 2
    for name, text in texts.items():
        (given.folder / name).write_text(text)
    (given.folder / "main.sh").chmod(0o755)
    where = shlex.quote(str(given.folder))
    print(f"Written to {given.folder}: {', '.join(texts)}. Fill in 1 to 4, and after every change:\n")
    print(f"docker build -q -t {given.folder.name} {where} &&")
    print(f"    uv run python -m turning_point.check {where}/incident.toml --docker")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
