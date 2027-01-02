# Sent to every member of the group. Only the combined exit status goes to the learner.

# The shop has ten seconds to place its orders. On a disk that stands still it looks broken and is not.
# So time small writes meanwhile. If one took over two seconds, this grade is no answer (126).
pace=$(mktemp -d /run/pace.XXXXXX) || exit 126
tick() { read -r up _ < /proc/uptime && up=${up%.*}${up#*.}; }
tick && echo "$up" > "$pace/began" && echo 0 > "$pace/worst" || exit 126
(
    worst=0
    while tick; do
        began=$up
        echo "$began" > "$pace/began"
        dd if=/dev/zero of=/var/tmp/pace bs=4096 count=1 conv=fsync 2> /dev/null || exit
        tick
        if [ $((up - began)) -gt "$worst" ]; then
            worst=$((up - began))
            echo "$worst" > "$pace/worst"
        fi
        sleep 0.2
    done
) > /dev/null 2>&1 &
writer=$!

grade() (
case "$ROLE" in
    app)
        /incident/solved.sh
        status=$?
        echo "shop exit $status"
        exit "$status" ;;
    primary|standby)
        data=/var/lib/postgresql/data
        if [ ! -e "$data/postmaster.pid" ]; then
            # Require an initialized cluster and pg_ctl's specific "not running" answer.
            test -s "$data/PG_VERSION" && test ! -S /var/run/postgresql/.s.PGSQL.5432 || exit 126
            su postgres -c "/usr/lib/postgresql/17/bin/pg_ctl status -D $data" >/dev/null
            test "$?" = 3 || exit 126
            echo stopped
            test "$ROLE" = primary
            exit $?
        fi ;;
    *) exit 126 ;;
esac

# A refused connection or an unrelated SQL error is no answer.
python3 - <<'PY'
import os
import sys

import psycopg2

try:
    db = psycopg2.connect(host="/var/run/postgresql", dbname="shop", user="shop", connect_timeout=3)
    try:
        with db.cursor() as cursor:
            cursor.execute("insert into orders (id, customer) values (-1, 'write test')")
        writer = True
    except psycopg2.errors.ReadOnlySqlTransaction:
        writer = False
    finally:
        db.rollback()
        db.close()
except psycopg2.Error as error:
    print(error, file=sys.stderr)
    sys.exit(126)
print("writable" if writer else "read-only")
sys.exit(0 if writer == (os.environ["ROLE"] == "standby") else 10)
PY
status=$?
# A Python exception must not look like an ordinary failed grade.
case "$status" in 0) exit 0 ;; 10) exit 1 ;; *) exit 126 ;; esac
)
grade
status=$?
kill "$writer"
read -r worst < "$pace/worst" && read -r began < "$pace/began" && tick || exit 126
[ $((up - began)) -le "$worst" ] || worst=$((up - began))
echo "no write took over $((worst * 10)) ms"
[ "$worst" -le 200 ] || exit 126
exit "$status"
