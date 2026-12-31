#!/bin/sh
# All that can still matter. It only reads: `--no-lock` leaves no lock behind, and what is restored goes to /run.
restic() { command restic -r rest:http://127.0.0.1:8000/backup -p /srv/password --no-cache --no-lock "$@" 2> /dev/null; }
days=$(restic snapshots --json | grep -o '"paths":\["[^"]*' | sed 's/.*-//' | sort | xargs)
locks=$(restic list locks | grep -c .)
if restic check > /dev/null; then check=good; else check=damaged; fi

folder=gone
(cd / && grep 2023-08-17 /srv/checksums | sha256sum -c) > /dev/null 2>&1 && folder=there
fourth="not in the repository"
case $days in *17*)
    rm -rf /run/restored
    restic restore latest --path /srv/export/2023-08-17 --target /run/restored > /dev/null
    if (cd /run/restored && grep 2023-08-17 /srv/checksums | sha256sum -c) > /dev/null 2>&1
    then fourth="in a good snapshot"; else fourth="in a snapshot that cannot be restored"; fi
    rm -rf /run/restored ;;
esac

backup="not running"
if pgrep -f 'pack-size 4 backup /srv/export' > /dev/null; then
    backup="running, its first pack is there"
    [ -e "$(head -n 1 /run/first-pack)" ] || backup="running, its first pack is gone"
fi
echo "{\"days\": \"$days\", \"check\": \"$check\", \"locks\": $locks, \"backup\": \"$backup\", \
\"fourth_day\": \"$fourth\", \"its_folder\": \"$folder\"}"
