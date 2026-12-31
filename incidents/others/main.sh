#!/bin/bash
# The first program of the machine: start Docker, as a server does at boot, and nothing else. The authors'
# containers have restart: "no", so after a power cut Docker is there and none of them runs.
mountpoint -q /sys/fs/cgroup || mount -t cgroup2 none /sys/fs/cgroup
if [ -e /sys/fs/cgroup/cgroup.type ]; then  # only when this machine is itself a container
    mkdir -p /sys/fs/cgroup/init
    xargs -rn1 < /sys/fs/cgroup/cgroup.procs > /sys/fs/cgroup/init/cgroup.procs 2> /dev/null
fi
sed 's/ / +/g; s/^/+/' /sys/fs/cgroup/cgroup.controllers > /sys/fs/cgroup/cgroup.subtree_control
dockerd > /var/log/dockerd.log 2>&1 &
while :; do
    sleep 3600 &
    wait $!
done
