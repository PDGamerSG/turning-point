-- One payout, the usual way: take a job that nobody else works on, do it, book it, remove it, commit.
begin;
select id, account, amount from payouts order by id limit 1 for update skip locked \gset
\if :{?id}
    \setenv PAYOUT :id
    \setenv AMOUNT :amount
    -- The bank acts on every order it receives. A rollback does not call the money back.
    \! echo "$PAYOUT $AMOUNT" >> /srv/bank/orders
    update accounts set balance = balance - :amount - 1 where id = :'account';
    update accounts set balance = balance + 1 where id = 'fees';
    insert into booked values (:id, :'account', :amount);
    delete from payouts where id = :id;
\else
    \echo no payout to do
\endif
commit;
