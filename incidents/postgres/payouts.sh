#!/bin/sh
# What cron runs. It goes on in the background and writes a log.
export PGAPPNAME=payouts
exec setsid -f psql -U postgres -d bank -v ON_ERROR_STOP=1 -f /srv/payouts/payouts.sql \
    >> /srv/payouts/log 2>&1 < /dev/null
