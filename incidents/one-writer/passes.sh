# Sent to every member of the group. Only the combined exit status goes to the learner.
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
