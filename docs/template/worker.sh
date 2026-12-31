#!/bin/sh
# The service: it holds letters in memory and sends them when it is told to. Put your own service here.
serve() {
    held=0
    while :; do
        read -r word count < /run/worker.in
        case $word in
            hold) held=$count ;;
            send) seq "$held" >> /data/sent; held=0 ;;
        esac
        echo "$held" > /run/worker.held
    done
}
case $1 in
    start)
        rm -f /run/worker.in && mkfifo /run/worker.in && echo 0 > /run/worker.held
        serve > /dev/null 2>&1 < /dev/null &
        echo $! > /run/worker.pid
        ;;
    restart) kill "$(cat /run/worker.pid)"; "$0" start ;;
    tell) shift; echo "$@" > /run/worker.in; sleep 0.2 ;;
esac
