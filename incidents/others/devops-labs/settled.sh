# Has every server of the lab come to rest? It prints nothing, and only its exit code is used.
# A server that is not running is at rest. One that runs must have booted, and cron must have had its minute,
# because a job of every minute may not have fired yet. The older solver waits for the same two things.
docker info > /dev/null 2>&1 || exit 1
for host in lnx-srv lnx-client; do
    [ "$(docker inspect -f '{{.State.Running}}' "$host" 2> /dev/null)" = true ] || continue
    docker exec "$host" sh -c '
        case $(systemctl is-system-running) in running | degraded) ;; *) exit 1 ;; esac
        since=$(systemctl show cron.service -p ActiveEnterTimestampMonotonic --value)
        [ "${since:-0}" = 0 ] && exit 0
        read -r up rest < /proc/uptime
        [ $((${up%.*} - since / 1000000)) -ge 65 ]
    ' > /dev/null 2>&1 || exit 1
done
