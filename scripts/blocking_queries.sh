#!/usr/bin/env bash
# What do the usual queries for "who blocks whom" show when the blocker is a prepared transaction?
#   docker build -t turning-point-postgres-queue incidents/postgres-queue && scripts/blocking_queries.sh
# The two public queries are read from their pages and not copied into this repository. Needs Docker and curl.
set -euo pipefail
cd "$(dirname "$0")/.."
box=tp-blocking-$$ tmp=$(mktemp -d)
trap 'docker stop -t 1 "$box" > /dev/null 2>&1 || true' EXIT

curl -sfL -A Mozilla/5.0 https://wiki.postgresql.org/wiki/Lock_Monitoring | python3 -c '
import html, re, sys
text = html.unescape(re.sub(r"<[^>]+>", "", sys.stdin.read())).replace("\xa0", " ")
start = text.index("SELECT blocked_locks.pid")
print(text[start : text.index(";", start) + 1])' > "$tmp/wiki.sql"
curl -sfL https://gitlab.com/gitlab-com/runbooks/-/raw/master/docs/patroni/postgresql-locking.md |
    sed -n '/^with recursive l as (/,/^order by/p' | sed '/^order by/{s/$/;/;q;}' > "$tmp/gitlab.sql"
# The smallest repair of the wiki's query: do not compare with nothing, and do not drop what has no process.
sed -e 's/blocking_locks.pid != blocked_locks.pid/blocking_locks.pid IS DISTINCT FROM blocked_locks.pid/' \
    -e 's/JOIN pg_catalog.pg_stat_activity blocking_activity/LEFT &/' "$tmp/wiki.sql" > "$tmp/wiki-repaired.sql"
if cmp -s "$tmp/wiki.sql" "$tmp/wiki-repaired.sql"; then echo "the wiki's query has changed" >&2; exit 1; fi

sql() { docker exec -i "$box" psql -X -U postgres -d shop "$@"; }
ask() { echo; echo "-- $1"; sql -P pager=off < "$2" | cut -c1-160; }
behind() { docker exec -d "$box" sh -c "(echo \"$1\"; sleep 100) | psql -X -U postgres -d shop"; sleep 1; }

for case in live dead ordinary table restarted innocent advisory two; do
    docker run --rm -d --network none --name "$box" "${IMAGE:-turning-point-postgres-queue}" > /dev/null
    until sql -c 'select 1' > /dev/null 2>&1; do sleep 0.5; done
    sleep 1
    case $case in
        live) title="a prepared transaction blocks a delete"; docker exec "$box" /incident/arm.sh live ;;
        dead) title="the same, but the delete has been ended: nobody waits"; docker exec "$box" /incident/arm.sh dead ;;
        ordinary) title="an open session blocks a delete"
            behind 'begin; update orders set id = id where id = 1;'; behind 'delete from orders;' ;;
        table) title="a prepared transaction blocks a lock on the whole table"
            docker exec "$box" /incident/arm.sh dead; behind 'begin; lock table orders;' ;;
        restarted) title="PostgreSQL was restarted, then a delete runs into the prepared transaction"
            docker exec "$box" /incident/arm.sh dead
            docker exec "$box" gosu postgres pg_ctl restart -D /var/lib/postgresql/data -m fast -l /tmp/restart.log > /dev/null
            behind 'delete from orders;' ;;
        innocent) title="a second prepared transaction holds a lock that does not conflict"
            docker exec "$box" /incident/arm.sh dead
            sql -c "begin; lock table orders in access share mode; prepare transaction 'innocent';" > /dev/null
            behind 'begin; lock table orders in share mode;' ;;
        advisory) title="a prepared transaction holds an advisory lock"
            sql -c "begin; select pg_advisory_xact_lock(7); prepare transaction 'advisory-7';" > /dev/null
            behind 'select pg_advisory_lock(7);' ;;
        two) title="two sessions wait for the same prepared transaction"
            docker exec "$box" /incident/arm.sh live; behind 'delete from orders where true;' ;;
    esac
    echo; echo "################ $case: $title"
    ask "PostgreSQL wiki, blocked and blocking activity" "$tmp/wiki.sql"
    ask "GitLab's runbook, tree of who blocks whom" "$tmp/gitlab.sql"
    ask "the wiki's query, repaired in two places" "$tmp/wiki-repaired.sql"
    echo; echo "-- one line"
    sql -P pager=off -c "select pid, pg_blocking_pids(pid), left(query, 60) from pg_stat_activity where cardinality(pg_blocking_pids(pid)) > 0"
    ask "scripts/who_blocks_whom.sql" scripts/who_blocks_whom.sql
    docker stop -t 1 "$box" > /dev/null
    until ! docker inspect "$box" > /dev/null 2>&1; do sleep 0.3; done
done
