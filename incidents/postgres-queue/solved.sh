#!/bin/sh
# The batch is in, every order is there, nothing is pending, and every order can be changed.
answer=$(psql -X -U postgres -d shop -Atq -v ON_ERROR_STOP=1 <<'SQL'
set lock_timeout = '1s';
begin;
update orders set state = state;
select count(*) = 436 and count(*) filter (where state = 'paid' and id <= 40) = 40
    and count(*) filter (where state = 'paid') = 40 and not exists (select from pg_prepared_xacts)
from orders;
rollback;
SQL
) && [ "$answer" = t ]
