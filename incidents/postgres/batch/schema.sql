-- Books. The official image runs this once, when the database is new.
create database books;
\connect books
create table runs (id int primary key, state text not null, note text);
-- No unique key: the table takes the same line twice, as many real ones do.
create table ledger (run int not null, line int not null, account int not null, cents bigint not null);
insert into runs values (416, 'done'), (417, 'new');
insert into ledger select 416, n, 1000 + n * 37 % 900, 100 + n * 7919 % 3000 from generate_series(1, 12) n;
-- The batch signs in as itself, and may be there twice but not without end.
create role batch login connection limit 2;
grant select, insert on ledger to batch;
grant select, update on runs to batch;
