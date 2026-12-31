#!/bin/sh
# Break the machine. A step that fails must fail the script, or a healthy machine is taken for a broken one.
set -e
/incident/worker.sh tell hold 3
[ "$(cat /run/worker.held)" = 3 ]
