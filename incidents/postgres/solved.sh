#!/bin/sh
# Paid once, booked once, no money lost, nobody's unsaved change let in, and the shop can work again.
[ "$(cat /srv/bank/orders)" = "17 250" ] || exit 1
answer=$(psql -X -U postgres -d bank -Atq -v ON_ERROR_STOP=1 <<'SQL'
set lock_timeout = '1s';
begin;
update accounts set phone = phone;
select (select count(*) from payouts) = 0
    and (select array_agg(payout) from booked) = array[17]
    and (select balance from accounts where id = 'alice') = 900 - 250 - 1
    and (select balance from accounts where id = 'fees') = 40 + 1;
rollback;
SQL
) && [ "$answer" = t ]
