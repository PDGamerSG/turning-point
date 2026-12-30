#!/bin/sh
# Runs once, while the image is built: users, folders, tools and an empty database.
set -eu

useradd --system --no-create-home --shell /usr/sbin/nologin app
useradd --system --no-create-home --shell /usr/sbin/nologin world
useradd --create-home --shell /bin/bash ops

install -d -m 755 /etc/room /etc/room/units /var/log/room /srv/inbox
install -d -m 755 -o ops -g ops /etc/room/conf
install -d -m 750 -o root -g app /etc/room/keys
install -d -m 755 -o app -g app /var/lib/room
install -d -m 700 -o world -g world /var/lib/world

tool() {
    printf '#!/bin/sh\nexec /usr/bin/python3 -I -m opsroom.tools.%s "$@"\n' "$2" > "/usr/local/bin/$1"
    chmod 755 "/usr/local/bin/$1"
}
for file in /usr/lib/python3/dist-packages/opsroom/tools/[a-z]*.py; do
    name=$(basename "$file" .py)
    [ "$name" = base ] && continue
    tool "$name" "$name"
done
# People reach for these out of habit; they are the same tool.
for habit in systemctl service supervisorctl; do tool "$habit" svc; done

# For the room's own scripts. Operators work with the services' tools, not with the database.
bin=/usr/lib/postgresql/17/bin
install -d -m 755 /usr/lib/room
printf '#!/bin/sh\nexport PGDATABASE="${PGDATABASE:-shop}" PAGER=cat\nexec %s/psql "$@"\n' "$bin" > /usr/lib/room/psql
chmod 755 /usr/lib/room/psql
rm -f /usr/bin/psql

data=/var/lib/postgresql/data
as_postgres() { runuser -u postgres -- "$@"; }
install -d -m 755 -o postgres -g postgres /run/postgresql
as_postgres $bin/initdb -D $data --auth=reject --encoding=UTF8 --locale=C.UTF-8 --wal-segsize=1 > /dev/null
cat > $data/pg_hba.conf <<'HBA'
# Each program signs in as itself. The operator may also use 127.0.0.1.
local all all peer
host  all ops samehost trust
HBA
cat >> $data/postgresql.conf <<'CONF'
listen_addresses = '127.0.0.1'
unix_socket_directories = '/run/postgresql'
shared_buffers = 16MB
max_connections = 40
max_wal_size = 32MB
min_wal_size = 4MB
max_parallel_workers = 0
max_logical_replication_workers = 0
jit = off
# Notice within a second when a program died while its query waits for a lock.
client_connection_check_interval = 1s
# After a crash, flush the disk with one call instead of file by file.
recovery_init_sync_method = syncfs
log_checkpoints = off
CONF
as_postgres $bin/pg_ctl -D $data -w -l /dev/null start > /dev/null
as_postgres $bin/psql -q -v ON_ERROR_STOP=1 <<'SQL'
create role app login;
create role ops login;
grant pg_monitor, pg_signal_backend to ops;
create database shop owner app;
SQL
as_postgres $bin/psql -q -v ON_ERROR_STOP=1 -d shop <<'SQL'
revoke create on schema public from public;
grant create on schema public to app;
alter default privileges grant select on tables to ops;
alter default privileges for role app grant select on tables to ops;
SQL
as_postgres $bin/pg_ctl -D $data -w -m fast stop > /dev/null
rm -rf /run/postgresql

/usr/bin/python3 -m compileall -q /usr/lib/python3/dist-packages/opsroom
