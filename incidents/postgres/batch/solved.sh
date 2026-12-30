#!/bin/sh
# Every line of run 417 booked once, run 416 as it was, nothing pending, and the row free for the next one.
wanted=$(awk -F, '{ lines++; cents += $4 } END { print lines "|" lines "|" cents }' /srv/batch/417.csv)
answer=$(psql -X -U postgres -d books -Atq -v ON_ERROR_STOP=1 <<'SQL'
set lock_timeout = '1s';
begin;
update runs set note = note;
select count(*), count(distinct line), sum(cents) from ledger where run = 417;
select (select state from runs where id = 417) = 'done'
    and (select count(*) from runs where note is not null) = 0
    and (select count(*) from ledger where run = 416) = 12
    and not exists (select from pg_prepared_xacts);
rollback;
SQL
) && [ "$answer" = "$wanted
t" ]
