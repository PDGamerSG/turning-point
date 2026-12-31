#!/bin/sh
# One image for three machines. A machine stops when its first program ends, and an operator may restart the
# service, so this program is not the service itself.
case "$ROLE" in
    primary | standby) "/incident/$ROLE.sh" start ;;
    app) /incident/shop.py start ;;
    *) echo "ROLE is primary, standby or app, not '$ROLE'" >&2; exit 1 ;;
esac
while :; do
    sleep 3600 &
    wait $!
done
