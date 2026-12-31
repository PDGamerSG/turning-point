#!/bin/sh
# arm.sh live   the backup of the fourth day is running, and its first pack has arrived
# arm.sh dead   the same, but then the backup is killed. Its lock and the folder of the day stay
set -eu
packs() { find /srv/repo/backup/data -type f -name '????????????????????????????????????????????????????????????????' | sort; }
packs > /run/packs.before
# So that no program has the number of the dead backup when somebody asks after a boot whether it still lives.
for _ in $(seq 2000); do /bin/true; done
setsid /incident/backup.sh > /dev/null 2>&1 < /dev/null &
for _ in $(seq 600); do
    packs | grep -vxFf /run/packs.before > /run/first-pack && break
    sleep 0.1
done
[ -s /run/first-pack ] && pgrep -x restic > /dev/null
if [ "$1" = dead ]; then
    pkill -KILL -f /incident/backup.sh
    pkill -KILL -x restic
    while pgrep -x restic > /dev/null; do sleep 0.1; done
fi
