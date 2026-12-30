#!/bin/sh
# All that can still matter, as JSON. The size as a word: a few pages more or less make no difference.
size=$(etcdctl endpoint status --write-out json | grep -o '"dbSize":[0-9]*' | grep -o '[0-9]*$') || exit 1
if [ "$size" -gt $((8 * 1024 * 1024)) ]; then file=full; else file=small; fi
yes() { if [ -n "$1" ]; then echo true; else echo false; fi; }
# Version 45 is an early report. Once compacted, etcd refuses to show it.
old=$(etcdctl get /shop/report --rev 45 --keys-only 2> /dev/null)
echo "{\"alarm\": $(yes "$(etcdctl alarm list)"), \"file\": \"$file\", \"old_versions\": $(yes "$old")," \
    "\"orders\": $(etcdctl get --prefix /shop/orders/ --keys-only | grep -c .)," \
    "\"report\": $(yes "$(etcdctl get /shop/report --keys-only)")}"
