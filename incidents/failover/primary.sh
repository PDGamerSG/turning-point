#!/bin/sh
# primary.sh start|stop|restart
set -eu
DATA=/var/lib/postgresql/data
ctl() { su postgres -c "/usr/lib/postgresql/17/bin/pg_ctl $1 -D $DATA -m fast -w -l /tmp/postgres.log" > /dev/null; }
# A fresh boot empties /run.
install -d -o postgres -g postgres -m 2775 /var/run/postgresql
case "$1" in
    start)
        if [ ! -e /srv/made ]; then
            # The image's own way to make a database: it starts a server, runs schema.sql, and ends it.
            docker-entrypoint.sh postgres --version > /dev/null 2>&1 || true
            docker-ensure-initdb.sh > /tmp/initdb.log 2>&1
            {
                echo "listen_addresses = '*'"
                echo "wal_level = replica"
                echo "max_wal_senders = 4"
                echo "wal_keep_size = 256MB"
                # Both are 60 seconds by default, by the clock on the wall. That clock jumps in a copy, by the
                # age of its point, and the two servers would hang up on each other. See README.md.
                echo "wal_sender_timeout = ${WAL_TIMEOUT:-2h}"
                echo "wal_receiver_timeout = ${WAL_TIMEOUT:-2h}"
            } >> "$DATA/postgresql.conf"
            echo "host replication all all trust" >> "$DATA/pg_hba.conf"
            sync
            touch /srv/made
        fi
        # Firewall rules are kept in a file, as usual, and come back with every boot.
        [ ! -e /etc/nftables.d/shop.nft ] || nft -f /etc/nftables.d/shop.nft
        ctl start
        ;;
    stop) ctl stop ;;
    restart) ctl restart ;;
esac
