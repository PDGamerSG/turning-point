#!/bin/sh
# What cron runs: one batch file, in the background, with a log.
export PGAPPNAME=batch
exec setsid -f psql -U batch -d books -v ON_ERROR_STOP=1 -f "/srv/batch/$1.sql" >> /srv/batch/log 2>&1 < /dev/null
