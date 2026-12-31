#!/bin/sh
# The daily job. As in the report, one job waits until the one before it is done. Nobody reads what restic says.
# The folder of the day is deleted when restic has reported success. That rule is ours.
exec 9> /run/backup.lock
flock 9
for day in /srv/export/*; do
    [ -d "$day" ] || continue
    restic -r rest:http://127.0.0.1:8000/backup -p /srv/password -o rest.connections=1 \
        --limit-upload 200 --pack-size 4 backup "$day" >> /srv/backup.log 2>&1 9>&- && rm -r "$day"
done
