#!/bin/sh
# The partner has carried out the order once and is at rest, no job is left, and the worker is there for the next.
[ "$(cat /srv/partner/done)" = "17 250" ] && [ "$(wget -qO- http://127.0.0.1:8088/)" = \
    '{"done":1,"working_on":0,"callers":0}' ] && /incident/ready.sh &&
    [ "$(psql -X -U postgres -d shop -Atc 'select count(*) from graphile_worker.jobs')" = 0 ]
