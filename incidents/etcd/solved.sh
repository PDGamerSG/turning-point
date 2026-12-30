#!/bin/sh
# No alarm, every order and the last report as before, and four more writes of 1 MiB go in.
[ -z "$(etcdctl alarm list)" ] && [ "$(etcdctl get --prefix /shop/ | sha256sum)" = "$(cat /srv/before)" ] || exit 1
for n in 1 2 3 4; do
    head -c 1048576 /dev/urandom | etcdctl put "/shop/probe/$n" > /dev/null || exit 1
done
