#!/bin/sh
# The database answers, the partner answers, and the worker is listening for jobs.
wget -qO /dev/null http://127.0.0.1:8088/ && [ "$(psql -X -U postgres -d shop -Atc \
    "select count(*) from pg_stat_activity where query like 'LISTEN \"jobs:insert\"%'" 2> /dev/null)" = 1 ]
