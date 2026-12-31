#!/bin/sh
# standby.sh start|promote
set -eu
DATA=/var/lib/postgresql/data
ctl() { su postgres -c "/usr/lib/postgresql/17/bin/pg_ctl $1 -D $DATA -w -l /tmp/postgres.log" > /dev/null; }
# A fresh boot empties /run.
install -d -o postgres -g postgres -m 2775 /var/run/postgresql
case "$1" in
    start)
        if [ ! -e /srv/made ]; then
            install -d -o postgres -g postgres -m 700 "$DATA"
            until su postgres -c "pg_isready -q -h primary -d shop"; do sleep 0.2; done
            su postgres -c "pg_basebackup -h primary -U postgres -D $DATA -R -X stream -c fast"
            sync
            touch /srv/made
        fi
        ctl start
        ;;
    promote) ctl promote ;;
esac
