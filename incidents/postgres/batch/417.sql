begin;
\copy ledger from '/srv/batch/417.csv' csv
update runs set state = 'done' where id = 417;
commit;
