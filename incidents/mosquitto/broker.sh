#!/bin/sh
# The broker, as a service: start, stop, restart (politely), reload, and save what waits to the disk.
answers() {
    mosquitto_pub -i probe -u shop -P shop -t probe -n > /dev/null 2>&1
}
case $1 in
    start)
        touch /run/mosquitto.log && chown mosquitto /run/mosquitto.log
        mosquitto -d -c /etc/mosquitto.conf
        for _ in $(seq 50); do answers && exit 0; sleep 0.1; done
        exit 1
        ;;
    stop)
        pkill -TERM -x mosquitto
        for _ in $(seq 50); do pgrep -x mosquitto > /dev/null || exit 0; sleep 0.1; done
        exit 1
        ;;
    restart) "$0" stop; "$0" start ;;
    reload) pkill -HUP -x mosquitto ;;
    # The signal only starts the saving. Whoever looks at the disk at once would find the old file.
    save) pkill -USR1 -x mosquitto && sleep 0.5 ;;
esac
