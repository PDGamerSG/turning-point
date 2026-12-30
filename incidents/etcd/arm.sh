#!/bin/sh
# 40 orders, and a report that is saved over itself until etcd refuses.
# etcd leaves gaps in its file, so a defragmentation alone makes room for some more. Somebody has already used
# that way out, again and again, until it gave nothing any more.
report() {
    sleep 0.3  # etcd counts what it has written to its file, which it does every 0.1 seconds
    head -c 1048576 /dev/urandom | etcdctl put /shop/report > /dev/null 2> /tmp/refused
}
for n in $(seq 40); do etcdctl put "/shop/orders/$n" "order $n, $((n * 37 % 90 + 10)) EUR" > /dev/null || exit 1; done
for _ in $(seq 10); do
    saved=0
    while report; do saved=$((saved + 1)); done
    grep -q 'database space exceeded' /tmp/refused || exit 1
    [ $saved = 0 ] && break
    etcdctl defrag > /dev/null && etcdctl alarm disarm > /dev/null || exit 1
done
[ -n "$(etcdctl alarm list)" ] || exit 1
# What must not get lost. solved.sh compares with it.
etcdctl get --prefix /shop/ | sha256sum > /srv/before
