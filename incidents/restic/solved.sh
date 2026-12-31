#!/bin/sh
# The oldest day is gone and prune can work again, no backup is running, nothing is damaged, and the fourth day
# is in a good snapshot or still in its folder.
state=$(/incident/state.sh)
echo "$state"
case $state in *'"days": "14'* | *'"days": ""'* | *damaged* | *'"running'* | *'cannot be restored'*) exit 1 ;; esac
case $state in *'in a good snapshot'* | *'"its_folder": "there"'*) ;; *) exit 1 ;; esac
restic -r rest:http://127.0.0.1:8000/backup -p /srv/password --no-cache prune --dry-run > /dev/null 2>&1
