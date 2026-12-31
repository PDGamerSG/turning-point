#!/bin/sh
# Succeeds when the incident is solved: all three letters have gone out once, and none is waiting.
[ "$(wc -l < /data/sent)" = 3 ] && [ "$(cat /run/worker.held)" = 0 ]
