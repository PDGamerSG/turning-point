#!/bin/sh
# Runs once, when the image is built. Three days are in the repository, and their folders are gone. The fourth
# day still has its folder. The repository has format 1, as in the report.
set -eu
mkdir -p /srv/repo /srv/export
echo secret > /srv/password
rest-server --path /srv/repo --no-auth --listen 127.0.0.1:8000 > /dev/null 2>&1 &
until nc -z 127.0.0.1 8000; do sleep 0.1; done
alias restic='restic -r rest:http://127.0.0.1:8000/backup -p /srv/password --no-cache'
restic init --repository-version 1
for day in 14 15 16 17; do
    mkdir "/srv/export/2023-08-$day"
    head -c 300000 /dev/urandom > "/srv/export/2023-08-$day/orders.db"
    [ $day = 17 ] && head -c 45000000 /dev/urandom > /srv/export/2023-08-17/scans.tar
    (cd / && find "srv/export/2023-08-$day" -type f -exec sha256sum {} +) >> /srv/checksums
    [ $day = 17 ] && break
    restic backup "/srv/export/2023-08-$day"
    rm -r "/srv/export/2023-08-$day"
done
restic check
kill %1
